"""Storage stats, policy persistence, safe manual/scheduled cleanup, Delete All, and ROI clip RPC client."""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import time
from typing import Any, Literal, Protocol
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from redis import Redis
from redis.exceptions import RedisError, TimeoutError as RedisTimeoutError
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from fa26ai42_backend.alert_visibility import hidden_event_expression
from fa26ai42_backend.configuration import ROOT
from fa26ai42_backend.models import (
    AlertDelivery,
    BehaviorHandlingTransition,
    BehaviorOccurrence,
    Camera,
    Event,
    EventEvidence,
    EventGroup,
    EventGroupHandlingOperation,
    EventHandlingTransition,
    EventTransition,
    Roi,
    User,
)
from fa26ai42_backend.security import verify_password

STORAGE_CONFIG_PATH = ROOT / "config" / "storage.yaml"
STORAGE_POLICY_REDIS_KEY = "storage-policy-v1"
HISTORY_RESET_CUTOFF_REDIS_KEY = "history-reset-cutoff-v1"
MEDIA_RPC_QUEUE = "media-rpc-queue-v1"
MEDIA_RPC_ONLINE_KEY = "media-rpc-online-v1"

EVIDENCE_AREAS = ("events", "behaviors")
CACHE_AREA = "_roi_clips_cache"
PROTECTED_DIRECTORIES = (
    "bussiness-test",
    "samples",
    "demo",
    "config-snapshots",
    "live",
    "live-v2",
)
SOURCE_EXCLUDED_DIRS = frozenset({"events", "behaviors", "_roi_clips_cache", "config-snapshots", "live", "live-v2"})
VIDEO_SOURCE_EXTENSIONS = frozenset({".mp4", ".mkv", ".mov", ".avi"})
POLICY_KEYS = (
    "delete_all_enabled",
    "auto_cleanup_enabled",
    "cleanup_interval_minutes",
    "clip_retention_days",
    "snapshot_retention_days",
    "media_max_gb",
    "history_retention_days",
    "preserve_unhandled",
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StorageSettingsPatch(StrictModel):
    delete_all_enabled: bool | None = None
    auto_cleanup_enabled: bool | None = None
    cleanup_interval_minutes: int | None = Field(default=None, ge=1, le=10080)
    clip_retention_days: int | None = Field(default=None, ge=1, le=3650)
    snapshot_retention_days: int | None = Field(default=None, ge=1, le=3650)
    media_max_gb: float | None = Field(default=None, gt=0, le=10000, allow_inf_nan=False)
    history_retention_days: int | None = Field(default=None, ge=1, le=3650)
    preserve_unhandled: bool | None = None


class StorageCleanupRequest(StrictModel):
    mode: Literal["orphans", "retention", "wipe_videos", "wipe_videos_and_snapshots"]
    dry_run: bool = True
    password: str | None = Field(default=None, min_length=1, max_length=1024, repr=False)


class DeleteAllRequest(StrictModel):
    password: str = Field(min_length=1, max_length=1024, repr=False)


class MediaRpcProtocol(Protocol):
    def call(self, action: str, payload: dict[str, Any], *, timeout: int = 15) -> dict[str, Any]: ...


def load_storage_defaults() -> dict[str, Any]:
    return json.loads(STORAGE_CONFIG_PATH.read_text(encoding="utf-8"))


def parse_iso_timestamp(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def extract_policy_view(config: dict[str, Any]) -> dict[str, Any]:
    return {key: config[key] for key in POLICY_KEYS if key in config}


def read_storage_policy(media_root: Path, redis: Redis | None = None) -> dict[str, Any]:
    merged = load_storage_defaults()
    policy_path = media_root.resolve() / "config-snapshots" / "storage-policy.json"
    loaded: dict[str, Any] | None = None

    if policy_path.is_file():
        try:
            raw = json.loads(policy_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                loaded = raw
        except (OSError, ValueError):
            loaded = None

    if loaded is None and redis is not None:
        try:
            redis_raw = redis.get(STORAGE_POLICY_REDIS_KEY)
            if isinstance(redis_raw, bytes):
                redis_raw = redis_raw.decode("utf-8")
            if isinstance(redis_raw, str):
                parsed = json.loads(redis_raw)
                if isinstance(parsed, dict):
                    loaded = parsed
        except (RedisError, ValueError, TypeError):
            loaded = None

    if loaded is not None:
        for key in POLICY_KEYS:
            if key in loaded:
                merged[key] = loaded[key]
    return merged


def _is_dir_writable(media_root: Path) -> bool:
    try:
        root = media_root.resolve()
        root.mkdir(parents=True, exist_ok=True)
        probe = root / f".rw-probe-{os.getpid()}-{uuid4().hex[:6]}"
        probe.write_text("", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _is_uuid_dirname(name: str) -> bool:
    try:
        UUID(name)
        return True
    except ValueError:
        return False


def _resolve_under_root(media_root: Path, relative_path: str) -> tuple[PurePosixPath, Path]:
    rel = PurePosixPath(relative_path)
    if (
        not relative_path
        or rel.is_absolute()
        or ".." in rel.parts
        or "\\" in relative_path
        or ":" in relative_path
        or relative_path.startswith("~")
    ):
        raise ValueError(f"Unsafe media path: {relative_path}")
    root = media_root.resolve()
    target = root.joinpath(*rel.parts).resolve()
    if not target.is_relative_to(root) or target == root:
        raise ValueError(f"Escaped media root: {relative_path}")
    return rel, target


def safe_relative_media_path(media_root: Path, relative_path: str) -> Path:
    rel, target = _resolve_under_root(media_root, relative_path)
    if len(rel.parts) < 2 or rel.parts[0] not in (*EVIDENCE_AREAS, CACHE_AREA):
        raise ValueError(f"Unsafe media path: {relative_path}")
    return target


def safe_relative_video_source(media_root: Path, relative_path: str) -> Path:
    _rel, target = _resolve_under_root(media_root, relative_path)
    return target


def _local_check_video_source(media_root: Path, relative_path: str) -> dict[str, Any]:
    try:
        target = safe_relative_video_source(media_root, relative_path)
    except ValueError:
        return {"ok": True, "exists": False, "invalid": True, "relative_path": relative_path, "size_bytes": 0}
    if not target.is_file() or target.is_symlink():
        return {"ok": True, "exists": False, "invalid": False, "relative_path": relative_path, "size_bytes": 0}
    try:
        size = int(target.stat().st_size)
    except OSError:
        return {"ok": True, "exists": False, "invalid": False, "relative_path": relative_path, "size_bytes": 0}
    return {"ok": True, "exists": True, "invalid": False, "relative_path": relative_path, "size_bytes": size}


def _local_list_video_sources(media_root: Path, *, limit: int = 500) -> dict[str, Any]:
    root = media_root.resolve()
    if not root.is_dir():
        return {"ok": True, "media_root": str(media_root), "items": []}
    items: list[dict[str, Any]] = []
    stack: list[tuple[str, bool]] = [(os.fspath(root), True)]
    while stack:
        current, is_top = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if is_top and entry.name in SOURCE_EXCLUDED_DIRS:
                                continue
                            stack.append((entry.path, False))
                        elif entry.is_file(follow_symlinks=False):
                            lower = entry.name.lower()
                            if lower.endswith(".part.mp4") or not any(lower.endswith(ext) for ext in VIDEO_SOURCE_EXTENSIONS):
                                continue
                            rel_posix = Path(entry.path).relative_to(root).as_posix()
                            parent_dir = PurePosixPath(rel_posix).parent.as_posix()
                            items.append(
                                {
                                    "relative_path": rel_posix,
                                    "size_bytes": int(entry.stat(follow_symlinks=False).st_size),
                                    "directory": "" if parent_dir == "." else parent_dir,
                                }
                            )
                    except OSError:
                        continue
        except OSError:
            continue
    items.sort(key=lambda item: (item["directory"], item["relative_path"]))
    return {"ok": True, "media_root": str(media_root), "items": items[: max(1, limit)]}


def _scan_dir_summary(directory: Path | str) -> tuple[int, int, int, int]:
    root_path = os.fspath(directory)
    if not os.path.isdir(root_path):
        return 0, 0, 0, 0
    total_bytes = 0
    total_files = 0
    clip_files = 0
    snapshot_files = 0
    stack = [root_path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            total_bytes += entry.stat(follow_symlinks=False).st_size
                            total_files += 1
                            lower = entry.name.lower()
                            if lower.endswith(".mp4") and not lower.endswith(".part.mp4"):
                                clip_files += 1
                            elif lower.endswith((".jpg", ".jpeg")):
                                snapshot_files += 1
                    except OSError:
                        continue
        except OSError:
            continue
    return total_bytes, total_files, clip_files, snapshot_files


def _dir_stats(directory: Path) -> tuple[int, int]:
    total_bytes, total_files, _, _ = _scan_dir_summary(directory)
    return total_bytes, total_files


def _remove_file_if_present(path: Path, *, dry_run: bool) -> tuple[int, int]:
    if not path.is_file() or path.is_symlink():
        return 0, 0
    try:
        size = path.stat().st_size
    except OSError:
        return 0, 0
    if not dry_run:
        path.unlink(missing_ok=True)
    return 1, size


def _remove_dir_tree(path: Path, *, dry_run: bool) -> tuple[int, int, int]:
    if not path.is_dir() or path.is_symlink():
        return 0, 0, 0
    total_bytes, total_files = _dir_stats(path)
    if not dry_run:
        shutil.rmtree(path, ignore_errors=True)
    return total_files, 1, total_bytes


def _prune_roi_cache_for_subject(media_root: Path, subject_type: str, subject_id: str, *, dry_run: bool) -> tuple[int, int]:
    folder = media_root.resolve() / CACHE_AREA / subject_type
    if not folder.is_dir():
        return 0, 0
    files = 0
    freed = 0
    prefix = f"{subject_id}_"
    for item in folder.iterdir():
        if item.is_file() and item.name.startswith(prefix):
            df, db = _remove_file_if_present(item, dry_run=dry_run)
            files += df
            freed += db
    return files, freed


def _local_stats(media_root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    root = media_root.resolve()
    now = time.time()
    grace = int(payload.get("grace_seconds", 120))
    known_events = set(payload.get("known_event_ids") or ())
    known_behaviors = set(payload.get("known_behavior_ids") or ())
    areas: dict[str, dict[str, int]] = {}
    orphan_event_ids: list[str] = []
    orphan_behavior_ids: list[str] = []
    orphan_bytes = 0
    total_clips = 0
    total_snapshots = 0

    sample_lookup: dict[tuple[str, str], str] = {}
    sample_sizes: dict[str, int] = {}
    for pair in (payload.get("sample_subjects") or ())[:50]:
        if len(pair) != 2:
            continue
        stype, sid = str(pair[0]), str(pair[1])
        if stype not in ("security_event", "behavior_occurrence") or not _is_uuid_dirname(sid):
            continue
        s_area = "events" if stype == "security_event" else "behaviors"
        key = f"{stype}:{sid}"
        sample_lookup[(s_area, sid)] = key
        sample_sizes[key] = 0

    for area in EVIDENCE_AREAS:
        area_dir = root / area
        area_bytes = 0
        area_files = 0
        known = known_events if area == "events" else known_behaviors
        orphans_out = orphan_event_ids if area == "events" else orphan_behavior_ids
        if area_dir.is_dir():
            try:
                with os.scandir(area_dir) as area_it:
                    for child in area_it:
                        try:
                            if child.is_symlink() or not child.is_dir(follow_symlinks=False):
                                continue
                        except OSError:
                            continue
                        c_bytes, c_files, c_clips, c_snaps = _scan_dir_summary(child.path)
                        area_bytes += c_bytes
                        area_files += c_files
                        total_clips += c_clips
                        total_snapshots += c_snaps
                        sample_key = sample_lookup.get((area, child.name))
                        if sample_key is not None:
                            sample_sizes[sample_key] = c_bytes
                        if child.name not in known and _is_uuid_dirname(child.name):
                            try:
                                age = now - child.stat(follow_symlinks=False).st_mtime
                            except OSError:
                                age = 0
                            if age >= grace:
                                orphans_out.append(child.name)
                                orphan_bytes += c_bytes
            except OSError:
                pass
        areas[area] = {"bytes": area_bytes, "files": area_files}

    cache_bytes, cache_files = _dir_stats(root / CACHE_AREA)

    return {
        "ok": True,
        "stats": {
            "events_bytes": areas["events"]["bytes"],
            "events_files": areas["events"]["files"],
            "behaviors_bytes": areas["behaviors"]["bytes"],
            "behaviors_files": areas["behaviors"]["files"],
            "roi_cache_bytes": cache_bytes,
            "roi_cache_files": cache_files,
            "total_evidence_bytes": areas["events"]["bytes"] + areas["behaviors"]["bytes"] + cache_bytes,
            "total_clip_files": total_clips,
            "total_snapshot_files": total_snapshots,
            "orphan_event_ids": sorted(orphan_event_ids),
            "orphan_behavior_ids": sorted(orphan_behavior_ids),
            "orphan_directories_count": len(orphan_event_ids) + len(orphan_behavior_ids),
            "orphan_bytes": orphan_bytes,
            "sample_sizes": sample_sizes,
        },
    }


def _execute_local_media_action(media_root: Path, action: str, payload: dict[str, Any], redis: Redis | None = None) -> dict[str, Any]:
    root = media_root.resolve()
    if action == "list_media_sources":
        return _local_list_video_sources(root, limit=int(payload.get("limit", 500)))

    if action == "check_media_source":
        return _local_check_video_source(root, str(payload.get("source_rel_path") or ""))

    if action == "stats":
        return _local_stats(root, payload)

    if action == "write_policy":
        merged = {**read_storage_policy(root, redis), **dict(payload.get("patch") or {})}
        target = root / "config-snapshots" / "storage-policy.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        pending = target.with_name(f"storage-policy-{os.getpid()}.part")
        pending.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        pending.replace(target)
        return {"ok": True, "policy": merged}

    if action == "delete_single":
        stype = str(payload["subject_type"])
        sid = str(payload["subject_id"])
        if stype not in ("security_event", "behavior_occurrence") or not _is_uuid_dirname(sid):
            return {"ok": False, "error": "invalid_subject"}
        area = "events" if stype == "security_event" else "behaviors"
        subject_dir = safe_relative_media_path(root, f"{area}/{sid}")
        include_snapshots = bool(payload.get("include_snapshots", False))
        dry_run = bool(payload.get("dry_run", False))
        deleted_files, freed_bytes = _prune_roi_cache_for_subject(root, stype, sid, dry_run=dry_run)
        deleted_dirs = 0
        if subject_dir.is_dir():
            if include_snapshots:
                f, d, b = _remove_dir_tree(subject_dir, dry_run=dry_run)
                deleted_files += f
                deleted_dirs += d
                freed_bytes += b
            else:
                for item in subject_dir.iterdir():
                    if item.is_file() and item.suffix.lower() == ".mp4":
                        f, b = _remove_file_if_present(item, dry_run=dry_run)
                        deleted_files += f
                        freed_bytes += b
        return {"ok": True, "deleted_files": deleted_files, "deleted_directories": deleted_dirs, "freed_bytes": freed_bytes}

    if action == "cleanup":
        dry_run = bool(payload.get("dry_run", False))
        deleted_files = 0
        deleted_dirs = 0
        freed_bytes = 0
        for area, key in (("events", "orphan_event_ids"), ("behaviors", "orphan_behavior_ids")):
            for item_id in payload.get(key) or ():
                if _is_uuid_dirname(item_id):
                    f, d, b = _remove_dir_tree(safe_relative_media_path(root, f"{area}/{item_id}"), dry_run=dry_run)
                    deleted_files += f
                    deleted_dirs += d
                    freed_bytes += b
        for area, item_id in payload.get("delete_dirs") or ():
            if area in EVIDENCE_AREAS and _is_uuid_dirname(item_id):
                f, d, b = _remove_dir_tree(safe_relative_media_path(root, f"{area}/{item_id}"), dry_run=dry_run)
                deleted_files += f
                deleted_dirs += d
                freed_bytes += b
                cf, cb = _prune_roi_cache_for_subject(
                    root, "security_event" if area == "events" else "behavior_occurrence", item_id, dry_run=dry_run
                )
                deleted_files += cf
                freed_bytes += cb
        for rel in payload.get("delete_files") or ():
            target = safe_relative_media_path(root, rel)
            f, b = _remove_file_if_present(target, dry_run=dry_run)
            deleted_files += f
            freed_bytes += b
        wipe_videos_except = payload.get("wipe_videos_except")
        if wipe_videos_except is not None:
            for area in EVIDENCE_AREAS:
                keep = set(wipe_videos_except.get(area) or ())
                area_dir = root / area
                if area_dir.is_dir():
                    for child in area_dir.iterdir():
                        if not child.is_symlink() and child.is_dir() and child.name not in keep:
                            for file_item in child.iterdir():
                                if file_item.is_file() and not file_item.is_symlink() and file_item.suffix.lower() == ".mp4":
                                    f, b = _remove_file_if_present(file_item, dry_run=dry_run)
                                    deleted_files += f
                                    freed_bytes += b
        wipe_all_except = payload.get("wipe_all_except")
        if wipe_all_except is not None:
            for area in EVIDENCE_AREAS:
                keep = set(wipe_all_except.get(area) or ())
                area_dir = root / area
                if area_dir.is_dir():
                    for child in area_dir.iterdir():
                        if not child.is_symlink() and child.is_dir() and child.name not in keep:
                            f, d, b = _remove_dir_tree(child, dry_run=dry_run)
                            deleted_files += f
                            deleted_dirs += d
                            freed_bytes += b
        if payload.get("wipe_roi_cache"):
            cache_dir = root / CACHE_AREA
            if cache_dir.is_dir():
                for child in cache_dir.iterdir():
                    if child.is_symlink():
                        continue
                    if child.is_dir():
                        f, d, b = _remove_dir_tree(child, dry_run=dry_run)
                        deleted_files += f
                        deleted_dirs += d
                        freed_bytes += b
                    elif child.is_file():
                        f, b = _remove_file_if_present(child, dry_run=dry_run)
                        deleted_files += f
                        freed_bytes += b
        return {"ok": True, "deleted_files": deleted_files, "deleted_directories": deleted_dirs, "freed_bytes": freed_bytes}

    if action == "reset_all_media":
        dry_run = bool(payload.get("dry_run", False))
        deleted_files = 0
        deleted_dirs = 0
        freed_bytes = 0
        for area in (*EVIDENCE_AREAS, CACHE_AREA):
            area_dir = root / area
            if not area_dir.is_dir():
                continue
            for child in area_dir.iterdir():
                if child.is_symlink():
                    continue
                if child.is_dir():
                    f, d, b = _remove_dir_tree(child, dry_run=dry_run)
                    deleted_files += f
                    deleted_dirs += d
                    freed_bytes += b
                elif child.is_file():
                    f, b = _remove_file_if_present(child, dry_run=dry_run)
                    deleted_files += f
                    freed_bytes += b
        return {"ok": True, "deleted_files": deleted_files, "deleted_directories": deleted_dirs, "freed_bytes": freed_bytes}

    return {"ok": False, "error": "unknown_action"}


class RedisMediaRpcClient:
    """Delegate RW media operations to AI worker via Redis RPC with test-safe local fallback."""

    def __init__(self, redis: Redis, media_root: Path) -> None:
        self._redis = redis
        self._media_root = media_root

    def _should_use_remote_rpc(self, action: str) -> bool:
        if action == "export_roi_clip":
            return True
        if not _is_dir_writable(self._media_root):
            return True
        if not isinstance(self._redis, Redis):
            return True
        try:
            return bool(self._redis.get(MEDIA_RPC_ONLINE_KEY))
        except RedisError:
            return False

    def call(self, action: str, payload: dict[str, Any], *, timeout: int = 15) -> dict[str, Any]:
        if not self._should_use_remote_rpc(action):
            return _execute_local_media_action(self._media_root, action, payload, self._redis)

        reply_key = f"media-rpc-reply:{uuid4()}"
        envelope = json.dumps({"reply_key": reply_key, "action": action, **payload}, ensure_ascii=False)
        try:
            self._redis.rpush(MEDIA_RPC_QUEUE, envelope)
        except RedisError as exc:
            raise HTTPException(503, "Dịch vụ xử lý media hiện chưa khả dụng") from exc

        # Keep each BLPOP well below live_redis socket_timeout while honoring larger RPC deadlines.
        deadline = time.monotonic() + max(timeout, 1)
        popped = None
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            step = max(1, min(2, int(remaining) or 1))
            started = time.monotonic()
            try:
                popped = self._redis.blpop(reply_key, timeout=step)
            except RedisTimeoutError:
                if time.monotonic() >= deadline:
                    break
                continue
            except RedisError as exc:
                raise HTTPException(503, "Dịch vụ xử lý media hiện chưa khả dụng") from exc
            if popped:
                break
            if time.monotonic() - started < 0.2:
                break
        if not popped:
            raise HTTPException(503, "Dịch vụ xử lý media phản hồi quá thời gian")
        _, raw = popped
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        try:
            response = json.loads(raw)
        except (ValueError, TypeError) as exc:
            raise HTTPException(503, "Phản hồi từ dịch vụ media không hợp lệ") from exc
        if not isinstance(response, dict):
            raise HTTPException(503, "Phản hồi từ dịch vụ media không hợp lệ")
        if not response.get("ok"):
            if response.get("error") == "not_found":
                raise HTTPException(404, "Clip chưa sẵn sàng hoặc không tồn tại")
            raise HTTPException(503, "Không thể thực hiện thao tác trên kho media")
        return response


def verify_admin_password(user: User, password: str | None) -> None:
    if user.role != "admin":
        raise HTTPException(403, "Bạn không có quyền thực hiện thao tác này")
    if not password or not verify_password(password, user.password_hash):
        raise HTTPException(401, "Mật khẩu quản trị không đúng")


def request_roi_clip(
    session: Session,
    *,
    media_root: Path,
    rpc: MediaRpcProtocol,
    subject_type: Literal["security_event", "behavior_occurrence"],
    subject_id: UUID,
    camera_db_id: int,
    source_clip_path: str | None,
    highlight_roi_id: UUID | None,
) -> Path:
    if not source_clip_path:
        raise HTTPException(404, "Clip chưa sẵn sàng hoặc không tồn tại")
    try:
        safe_relative_media_path(media_root, source_clip_path)
    except ValueError:
        raise HTTPException(404, "Clip chưa sẵn sàng hoặc không tồn tại") from None

    rois = session.scalars(
        select(Roi)
        .where(
            Roi.camera_id == camera_db_id,
            Roi.deleted_at.is_(None),
            Roi.enabled.is_(True),
            Roi.system_rule.is_(None),
        )
        .order_by(Roi.id)
    ).all()
    roi_payloads = [
        {
            "public_id": str(roi.public_id),
            "name": roi.name,
            "rule_type": roi.rule_type,
            "enabled": roi.enabled,
            "coordinate_space": roi.coordinate_space,
            "polygon": roi.polygon,
        }
        for roi in rois
    ]
    defaults = load_storage_defaults()
    timeout = int(float(defaults.get("roi_export", {}).get("rpc_timeout_seconds", 45)))
    response = rpc.call(
        "export_roi_clip",
        {
            "source_rel_path": source_clip_path,
            "subject_type": subject_type,
            "subject_id": str(subject_id),
            "rois": roi_payloads,
            "highlight_roi_id": str(highlight_roi_id) if highlight_roi_id is not None else None,
        },
        timeout=timeout,
    )
    rel = response.get("relative_path")
    if not isinstance(rel, str):
        raise HTTPException(503, "Không thể tạo clip có khung ROI")
    try:
        target = safe_relative_media_path(media_root, rel)
    except ValueError as exc:
        raise HTTPException(503, "Đường dẫn clip ROI không hợp lệ") from exc
    if not target.is_file():
        raise HTTPException(404, "Clip ROI chưa sẵn sàng")
    return target


def list_camera_media_sources(media_root: Path, rpc: MediaRpcProtocol, *, limit: int = 500) -> dict[str, Any]:
    result = rpc.call("list_media_sources", {"limit": limit}, timeout=20)
    return {
        "media_root": str(result.get("media_root") or media_root),
        "items": list(result.get("items") or []),
    }


def verify_camera_media_source_exists(
    *,
    redis: Redis | None,
    rpc: MediaRpcProtocol,
    app_env: str,
    source_uri: str,
) -> None:
    worker_online = False
    if redis is not None:
        try:
            worker_online = bool(redis.get(MEDIA_RPC_ONLINE_KEY))
        except RedisError:
            worker_online = False
    if not worker_online and app_env != "production":
        return
    result = rpc.call("check_media_source", {"source_rel_path": source_uri}, timeout=15)
    if not result.get("exists"):
        raise HTTPException(
            status_code=422,
            detail=(
                f"Không tìm thấy tệp video trên kho máy chủ: {source_uri}. "
                "Hãy đặt tệp vào thư mục video được gắn hoặc chọn từ danh sách."
            ),
        )


def get_ui_flags(media_root: Path, redis: Redis | None, user: User) -> dict[str, bool]:
    if user.role != "admin":
        return {"delete_all_enabled": False}
    policy = read_storage_policy(media_root, redis)
    return {"delete_all_enabled": bool(policy.get("delete_all_enabled", False))}


def _recent_media_candidates(session: Session, limit: int = 50) -> list[dict[str, Any]]:
    event_rows = session.execute(
        select(Event.event_id, Event.event_type, Camera.name, Event.started_at, Event.clip_path, Event.snapshot_path)
        .join(Camera, Camera.id == Event.camera_id)
        .where(Event.deleted_at.is_(None), (Event.clip_path.is_not(None)) | (Event.snapshot_path.is_not(None)))
        .order_by(Event.started_at.desc())
        .limit(limit)
    ).all()
    behavior_rows = session.execute(
        select(
            BehaviorOccurrence.occurrence_id,
            BehaviorOccurrence.kind,
            Camera.name,
            BehaviorOccurrence.started_at,
            BehaviorOccurrence.clip_path,
            BehaviorOccurrence.snapshot_path,
        )
        .join(Camera, Camera.id == BehaviorOccurrence.camera_id)
        .where((BehaviorOccurrence.clip_path.is_not(None)) | (BehaviorOccurrence.snapshot_path.is_not(None)))
        .order_by(BehaviorOccurrence.started_at.desc())
        .limit(limit)
    ).all()
    merged: list[dict[str, Any]] = []
    for eid, kind, camera_name, started_at, clip_path, snapshot_path in event_rows:
        merged.append(
            {
                "subject_type": "security_event",
                "subject_id": str(eid),
                "kind": kind,
                "camera_name": camera_name,
                "started_at": started_at,
                "has_clip": bool(clip_path),
                "has_snapshot": bool(snapshot_path),
                "size_bytes": 0,
            }
        )
    for oid, kind, camera_name, started_at, clip_path, snapshot_path in behavior_rows:
        merged.append(
            {
                "subject_type": "behavior_occurrence",
                "subject_id": str(oid),
                "kind": kind,
                "camera_name": camera_name,
                "started_at": started_at,
                "has_clip": bool(clip_path),
                "has_snapshot": bool(snapshot_path),
                "size_bytes": 0,
            }
        )
    merged.sort(key=lambda item: item["started_at"], reverse=True)
    return merged[:limit]


def get_storage_stats(
    session: Session,
    *,
    media_root: Path,
    redis: Redis | None,
    rpc: MediaRpcProtocol,
) -> dict[str, Any]:
    policy = read_storage_policy(media_root, redis)
    known_event_ids = [str(item) for item in session.scalars(select(Event.event_id)).all()]
    known_behavior_ids = [str(item) for item in session.scalars(select(BehaviorOccurrence.occurrence_id)).all()]
    recent = _recent_media_candidates(session, limit=50)
    rpc_result = rpc.call(
        "stats",
        {
            "known_event_ids": known_event_ids,
            "known_behavior_ids": known_behavior_ids,
            "grace_seconds": int(policy.get("active_grace_seconds", 120)),
            "sample_subjects": [[item["subject_type"], item["subject_id"]] for item in recent],
        },
        timeout=50,
    )
    stats = dict(rpc_result.get("stats") or {})
    sample_sizes = dict(stats.pop("sample_sizes", None) or {})
    stats.pop("orphan_event_ids", None)
    stats.pop("orphan_behavior_ids", None)
    for item in recent:
        item["size_bytes"] = int(sample_sizes.get(f"{item['subject_type']}:{item['subject_id']}", 0))
        item["started_at"] = item["started_at"].isoformat()

    events_total = int(session.scalar(select(func.count()).select_from(Event)) or 0)
    events_hidden = int(session.scalar(select(func.count()).select_from(Event).where(hidden_event_expression())) or 0)
    behaviors_total = int(session.scalar(select(func.count()).select_from(BehaviorOccurrence)) or 0)
    evidence_total = int(session.scalar(select(func.count()).select_from(EventEvidence)) or 0)
    deliveries_total = int(session.scalar(select(func.count()).select_from(AlertDelivery)) or 0)

    return {
        "media_root": str(media_root),
        "protected_directories": list(PROTECTED_DIRECTORIES),
        "storage": stats,
        "database": {
            "events": events_total,
            "events_hidden": events_hidden,
            "behavior_occurrences": behaviors_total,
            "event_evidence": evidence_total,
            "deliveries": deliveries_total,
        },
        "policy": extract_policy_view(policy),
        "recent_items": recent,
    }


def update_storage_settings(
    *,
    media_root: Path,
    redis: Redis | None,
    rpc: MediaRpcProtocol,
    patch: StorageSettingsPatch,
) -> dict[str, Any]:
    changes = patch.model_dump(exclude_none=True)
    result = rpc.call("write_policy", {"patch": changes}, timeout=15)
    policy = dict(result.get("policy") or read_storage_policy(media_root, redis))
    if redis is not None:
        try:
            redis.set(STORAGE_POLICY_REDIS_KEY, json.dumps(policy, ensure_ascii=False))
        except RedisError:
            pass
    return extract_policy_view(policy)


def delete_subject_media(
    session: Session,
    *,
    rpc: MediaRpcProtocol,
    subject_type: Literal["security_event", "behavior_occurrence"],
    subject_id: UUID,
    include_snapshots: bool = False,
) -> dict[str, Any]:
    if subject_type == "security_event":
        row = session.scalar(select(Event).where(Event.event_id == subject_id).with_for_update())
        if row is None:
            raise HTTPException(404, "Không tìm thấy cảnh báo")
        if row.status == "active":
            raise HTTPException(409, "Không thể xóa bằng chứng khi cảnh báo đang diễn ra")
        result = rpc.call(
            "delete_single",
            {
                "subject_type": subject_type,
                "subject_id": str(subject_id),
                "include_snapshots": include_snapshots,
                "dry_run": False,
            },
            timeout=15,
        )
        row.clip_path = None
        if include_snapshots:
            row.snapshot_path = None
            session.execute(delete(EventEvidence).where(EventEvidence.event_id == row.id))
        row.revision += 1
        session.commit()
    else:
        row = session.scalar(
            select(BehaviorOccurrence).where(BehaviorOccurrence.occurrence_id == subject_id).with_for_update()
        )
        if row is None:
            raise HTTPException(404, "Không tìm thấy lượt hành vi")
        if row.status == "active":
            raise HTTPException(409, "Không thể xóa bằng chứng khi hành vi đang diễn ra")
        result = rpc.call(
            "delete_single",
            {
                "subject_type": subject_type,
                "subject_id": str(subject_id),
                "include_snapshots": include_snapshots,
                "dry_run": False,
            },
            timeout=15,
        )
        row.clip_path = None
        if include_snapshots:
            row.snapshot_path = None
        session.commit()

    return {
        "subject_type": subject_type,
        "subject_id": str(subject_id),
        "include_snapshots": include_snapshots,
        "deleted_files": int(result.get("deleted_files", 0)),
        "deleted_directories": int(result.get("deleted_directories", 0)),
        "freed_bytes": int(result.get("freed_bytes", 0)),
    }


def _delete_event_rows_safely(session: Session, event_db_ids: list[int]) -> int:
    if not event_db_ids:
        return 0
    session.execute(delete(AlertDelivery).where(AlertDelivery.event_id.in_(event_db_ids)))
    session.execute(delete(EventHandlingTransition).where(EventHandlingTransition.event_id.in_(event_db_ids)))
    session.execute(delete(EventTransition).where(EventTransition.event_id.in_(event_db_ids)))
    session.execute(delete(EventEvidence).where(EventEvidence.event_id.in_(event_db_ids)))
    session.execute(
        update(EventGroup).where(EventGroup.representative_event_id.in_(event_db_ids)).values(representative_event_id=None)
    )
    affected_group_ids = set(
        session.scalars(select(Event.group_id).where(Event.id.in_(event_db_ids), Event.group_id.is_not(None))).all()
    )
    session.execute(update(Event).where(Event.id.in_(event_db_ids)).values(group_id=None))
    deleted = int(session.execute(delete(Event).where(Event.id.in_(event_db_ids))).rowcount or 0)

    if affected_group_ids:
        still_used = set(
            session.scalars(select(Event.group_id).where(Event.group_id.in_(affected_group_ids), Event.group_id.is_not(None))).all()
        )
        referenced_alias = set(
            session.scalars(select(EventGroup.merged_into_id).where(EventGroup.merged_into_id.is_not(None))).all()
        )
        empty_groups = [gid for gid in affected_group_ids if gid not in still_used and gid not in referenced_alias]
        if empty_groups:
            session.execute(
                delete(EventGroupHandlingOperation).where(EventGroupHandlingOperation.requested_group_id.in_(empty_groups))
            )
            session.execute(delete(EventGroup).where(EventGroup.id.in_(empty_groups)))
    return deleted


def _delete_behavior_rows_safely(session: Session, behavior_db_ids: list[int]) -> int:
    if not behavior_db_ids:
        return 0
    session.execute(delete(AlertDelivery).where(AlertDelivery.behavior_occurrence_id.in_(behavior_db_ids)))
    session.execute(
        delete(BehaviorHandlingTransition).where(BehaviorHandlingTransition.occurrence_id.in_(behavior_db_ids))
    )
    return int(session.execute(delete(BehaviorOccurrence).where(BehaviorOccurrence.id.in_(behavior_db_ids))).rowcount or 0)


def run_storage_cleanup(
    session: Session,
    *,
    media_root: Path,
    redis: Redis | None,
    rpc: MediaRpcProtocol,
    user: User | None,
    body: StorageCleanupRequest,
) -> dict[str, Any]:
    if not body.dry_run and body.mode in ("wipe_videos", "wipe_videos_and_snapshots"):
        if user is None:
            raise HTTPException(401, "Cần xác thực quản trị viên")
        verify_admin_password(user, body.password)

    policy = read_storage_policy(media_root, redis)
    preserve_unhandled = bool(policy.get("preserve_unhandled", True))
    now = datetime.now(UTC)

    cleared_db_media_refs = 0
    deleted_db_events = 0
    deleted_db_behaviors = 0

    if body.mode == "orphans":
        known_event_ids = [str(x) for x in session.scalars(select(Event.event_id)).all()]
        known_behavior_ids = [str(x) for x in session.scalars(select(BehaviorOccurrence.occurrence_id)).all()]
        stats_res = rpc.call(
            "stats",
            {
                "known_event_ids": known_event_ids,
                "known_behavior_ids": known_behavior_ids,
                "grace_seconds": int(policy.get("active_grace_seconds", 120)),
            },
            timeout=50,
        )
        stats = stats_res.get("stats") or {}
        cleanup_res = rpc.call(
            "cleanup",
            {
                "dry_run": body.dry_run,
                "orphan_event_ids": stats.get("orphan_event_ids") or [],
                "orphan_behavior_ids": stats.get("orphan_behavior_ids") or [],
                "wipe_roi_cache": False,
            },
            timeout=55,
        )
        return {
            "dry_run": body.dry_run,
            "mode": body.mode,
            "deleted_files": int(cleanup_res.get("deleted_files", 0)),
            "deleted_directories": int(cleanup_res.get("deleted_directories", 0)),
            "freed_bytes": int(cleanup_res.get("freed_bytes", 0)),
            "cleared_db_media_refs": 0,
            "deleted_db_events": 0,
            "deleted_db_behaviors": 0,
        }

    if body.mode == "wipe_videos":
        active_events = [str(x) for x in session.scalars(select(Event.event_id).where(Event.status == "active")).all()]
        active_behaviors = [
            str(x) for x in session.scalars(select(BehaviorOccurrence.occurrence_id).where(BehaviorOccurrence.status == "active")).all()
        ]
        ev_clip_ids = session.scalars(select(Event.id).where(Event.status == "ended", Event.clip_path.is_not(None))).all()
        beh_clip_ids = session.scalars(
            select(BehaviorOccurrence.id).where(BehaviorOccurrence.status == "ended", BehaviorOccurrence.clip_path.is_not(None))
        ).all()
        cleared_db_media_refs = len(ev_clip_ids) + len(beh_clip_ids)

        cleanup_res = rpc.call(
            "cleanup",
            {
                "dry_run": body.dry_run,
                "wipe_roi_cache": True,
                "wipe_videos_except": {"events": active_events, "behaviors": active_behaviors},
            },
            timeout=60,
        )
        if not body.dry_run:
            if ev_clip_ids:
                session.execute(update(Event).where(Event.id.in_(ev_clip_ids)).values(clip_path=None))
            if beh_clip_ids:
                session.execute(update(BehaviorOccurrence).where(BehaviorOccurrence.id.in_(beh_clip_ids)).values(clip_path=None))
            session.commit()
        return {
            "dry_run": body.dry_run,
            "mode": body.mode,
            "deleted_files": int(cleanup_res.get("deleted_files", 0)),
            "deleted_directories": int(cleanup_res.get("deleted_directories", 0)),
            "freed_bytes": int(cleanup_res.get("freed_bytes", 0)),
            "cleared_db_media_refs": cleared_db_media_refs,
            "deleted_db_events": 0,
            "deleted_db_behaviors": 0,
        }

    if body.mode == "wipe_videos_and_snapshots":
        active_events = [str(x) for x in session.scalars(select(Event.event_id).where(Event.status == "active")).all()]
        active_behaviors = [
            str(x) for x in session.scalars(select(BehaviorOccurrence.occurrence_id).where(BehaviorOccurrence.status == "active")).all()
        ]
        ev_ids = session.scalars(
            select(Event.id).where(Event.status == "ended", (Event.clip_path.is_not(None)) | (Event.snapshot_path.is_not(None)))
        ).all()
        beh_ids = session.scalars(
            select(BehaviorOccurrence.id).where(
                BehaviorOccurrence.status == "ended",
                (BehaviorOccurrence.clip_path.is_not(None)) | (BehaviorOccurrence.snapshot_path.is_not(None)),
            )
        ).all()
        cleared_db_media_refs = len(ev_ids) + len(beh_ids)
        cleanup_res = rpc.call(
            "cleanup",
            {
                "dry_run": body.dry_run,
                "wipe_roi_cache": True,
                "wipe_all_except": {"events": active_events, "behaviors": active_behaviors},
            },
            timeout=60,
        )
        if not body.dry_run:
            if ev_ids:
                session.execute(update(Event).where(Event.id.in_(ev_ids)).values(clip_path=None, snapshot_path=None))
                session.execute(delete(EventEvidence).where(EventEvidence.event_id.in_(ev_ids)))
            if beh_ids:
                session.execute(
                    update(BehaviorOccurrence).where(BehaviorOccurrence.id.in_(beh_ids)).values(clip_path=None, snapshot_path=None)
                )
            session.commit()
        return {
            "dry_run": body.dry_run,
            "mode": body.mode,
            "deleted_files": int(cleanup_res.get("deleted_files", 0)),
            "deleted_directories": int(cleanup_res.get("deleted_directories", 0)),
            "freed_bytes": int(cleanup_res.get("freed_bytes", 0)),
            "cleared_db_media_refs": cleared_db_media_refs,
            "deleted_db_events": 0,
            "deleted_db_behaviors": 0,
        }

    # retention mode: prune old history, old clips/snapshots, and orphans
    history_cutoff = now - timedelta(days=int(policy.get("history_retention_days", 90)))
    clip_cutoff = now - timedelta(days=int(policy.get("clip_retention_days", 7)))
    snap_cutoff = now - timedelta(days=int(policy.get("snapshot_retention_days", 30)))

    ev_hist_stmt = select(Event.id, Event.event_id).where(Event.status == "ended", Event.ended_at < history_cutoff)
    beh_hist_stmt = select(BehaviorOccurrence.id, BehaviorOccurrence.occurrence_id).where(
        BehaviorOccurrence.status == "ended", BehaviorOccurrence.ended_at < history_cutoff
    )
    if preserve_unhandled:
        ev_hist_stmt = ev_hist_stmt.where(Event.handling_status != "new")
        beh_hist_stmt = beh_hist_stmt.where(BehaviorOccurrence.handling_status != "new")

    expired_ev_rows = session.execute(ev_hist_stmt).all()
    expired_beh_rows = session.execute(beh_hist_stmt).all()
    expired_ev_ids = [row[0] for row in expired_ev_rows]
    expired_beh_ids = [row[0] for row in expired_beh_rows]

    delete_dirs: list[list[str]] = [["events", str(row[1])] for row in expired_ev_rows] + [
        ["behaviors", str(row[1])] for row in expired_beh_rows
    ]
    deleted_db_events = len(expired_ev_ids)
    deleted_db_behaviors = len(expired_beh_ids)

    delete_files: list[str] = []
    clear_ev_clip_ids: list[int] = []
    clear_beh_clip_ids: list[int] = []
    clear_ev_snap_ids: list[int] = []
    clear_beh_snap_ids: list[int] = []

    ev_clip_q = select(Event.id, Event.clip_path).where(
        Event.status == "ended", Event.ended_at < clip_cutoff, Event.clip_path.is_not(None), Event.id.not_in(expired_ev_ids or [-1])
    )
    beh_clip_q = select(BehaviorOccurrence.id, BehaviorOccurrence.clip_path).where(
        BehaviorOccurrence.status == "ended",
        BehaviorOccurrence.ended_at < clip_cutoff,
        BehaviorOccurrence.clip_path.is_not(None),
        BehaviorOccurrence.id.not_in(expired_beh_ids or [-1]),
    )
    ev_snap_q = select(Event.id, Event.snapshot_path).where(
        Event.status == "ended",
        Event.ended_at < snap_cutoff,
        Event.snapshot_path.is_not(None),
        Event.id.not_in(expired_ev_ids or [-1]),
    )
    beh_snap_q = select(BehaviorOccurrence.id, BehaviorOccurrence.snapshot_path).where(
        BehaviorOccurrence.status == "ended",
        BehaviorOccurrence.ended_at < snap_cutoff,
        BehaviorOccurrence.snapshot_path.is_not(None),
        BehaviorOccurrence.id.not_in(expired_beh_ids or [-1]),
    )
    if preserve_unhandled:
        ev_clip_q = ev_clip_q.where(Event.handling_status != "new")
        beh_clip_q = beh_clip_q.where(BehaviorOccurrence.handling_status != "new")
        ev_snap_q = ev_snap_q.where(Event.handling_status != "new")
        beh_snap_q = beh_snap_q.where(BehaviorOccurrence.handling_status != "new")

    for eid, clip_path in session.execute(ev_clip_q).all():
        clear_ev_clip_ids.append(eid)
        if clip_path:
            delete_files.append(clip_path)
    for bid, clip_path in session.execute(beh_clip_q).all():
        clear_beh_clip_ids.append(bid)
        if clip_path:
            delete_files.append(clip_path)
    for eid, snap_path in session.execute(ev_snap_q).all():
        clear_ev_snap_ids.append(eid)
        if snap_path:
            delete_files.append(snap_path)
    for bid, snap_path in session.execute(beh_snap_q).all():
        clear_beh_snap_ids.append(bid)
        if snap_path:
            delete_files.append(snap_path)

    known_event_ids = [str(x) for x in session.scalars(select(Event.event_id)).all()]
    known_behavior_ids = [str(x) for x in session.scalars(select(BehaviorOccurrence.occurrence_id)).all()]
    stats_res = rpc.call(
        "stats",
        {
            "known_event_ids": known_event_ids,
            "known_behavior_ids": known_behavior_ids,
            "grace_seconds": int(policy.get("active_grace_seconds", 120)),
        },
        timeout=50,
    )
    stats = stats_res.get("stats") or {}

    cleanup_res = rpc.call(
        "cleanup",
        {
            "dry_run": body.dry_run,
            "orphan_event_ids": stats.get("orphan_event_ids") or [],
            "orphan_behavior_ids": stats.get("orphan_behavior_ids") or [],
            "delete_dirs": delete_dirs,
            "delete_files": delete_files,
            "wipe_roi_cache": False,
        },
        timeout=60,
    )

    cleared_db_media_refs = len(clear_ev_clip_ids) + len(clear_beh_clip_ids) + len(clear_ev_snap_ids) + len(clear_beh_snap_ids)

    # Enforce storage ceiling (media_max_gb) across remaining closed clips if still over quota
    max_bytes = int(float(policy.get("media_max_gb", 15.0)) * (1024**3))
    projected_bytes = int(stats.get("total_evidence_bytes", 0)) - int(cleanup_res.get("freed_bytes", 0))
    quota_files: list[str] = []
    quota_ev_ids: list[int] = []
    quota_beh_ids: list[int] = []
    if projected_bytes > max_bytes:
        extra_ev = session.execute(
            select(Event.id, Event.clip_path, Event.ended_at)
            .where(
                Event.status == "ended",
                Event.clip_path.is_not(None),
                Event.id.not_in(expired_ev_ids + clear_ev_clip_ids or [-1]),
            )
            .order_by(Event.ended_at.asc())
            .limit(500)
        ).all()
        extra_beh = session.execute(
            select(BehaviorOccurrence.id, BehaviorOccurrence.clip_path, BehaviorOccurrence.ended_at)
            .where(
                BehaviorOccurrence.status == "ended",
                BehaviorOccurrence.clip_path.is_not(None),
                BehaviorOccurrence.id.not_in(expired_beh_ids + clear_beh_clip_ids or [-1]),
            )
            .order_by(BehaviorOccurrence.ended_at.asc())
            .limit(500)
        ).all()
        oldest_clips = sorted(
            [("ev", row[0], row[1], row[2]) for row in extra_ev if row[1]]
            + [("beh", row[0], row[1], row[2]) for row in extra_beh if row[1]],
            key=lambda item: item[3] or now,
        )
        over_by = projected_bytes - max_bytes
        for kind, db_id, rel, _ in oldest_clips:
            if over_by <= 0:
                break
            quota_files.append(rel)
            if kind == "ev":
                quota_ev_ids.append(db_id)
            else:
                quota_beh_ids.append(db_id)
            try:
                p = safe_relative_media_path(media_root, rel)
                est_size = p.stat().st_size if p.is_file() else 0
            except (OSError, ValueError):
                est_size = 0
            over_by -= max(1, est_size)

    extra_cleanup = (
        rpc.call("cleanup", {"dry_run": body.dry_run, "delete_files": quota_files}, timeout=30)
        if quota_files
        else {"deleted_files": 0, "deleted_directories": 0, "freed_bytes": 0}
    )
    cleared_db_media_refs += len(quota_ev_ids) + len(quota_beh_ids)

    if not body.dry_run:
        if clear_ev_clip_ids or quota_ev_ids:
            session.execute(update(Event).where(Event.id.in_(clear_ev_clip_ids + quota_ev_ids)).values(clip_path=None))
        if clear_beh_clip_ids or quota_beh_ids:
            session.execute(
                update(BehaviorOccurrence)
                .where(BehaviorOccurrence.id.in_(clear_beh_clip_ids + quota_beh_ids))
                .values(clip_path=None)
            )
        if clear_ev_snap_ids:
            session.execute(update(Event).where(Event.id.in_(clear_ev_snap_ids)).values(snapshot_path=None))
            session.execute(delete(EventEvidence).where(EventEvidence.event_id.in_(clear_ev_snap_ids)))
        if clear_beh_snap_ids:
            session.execute(
                update(BehaviorOccurrence).where(BehaviorOccurrence.id.in_(clear_beh_snap_ids)).values(snapshot_path=None)
            )
        deleted_db_events = _delete_event_rows_safely(session, expired_ev_ids)
        deleted_db_behaviors = _delete_behavior_rows_safely(session, expired_beh_ids)
        session.commit()

    return {
        "dry_run": body.dry_run,
        "mode": body.mode,
        "deleted_files": int(cleanup_res.get("deleted_files", 0)) + int(extra_cleanup.get("deleted_files", 0)),
        "deleted_directories": int(cleanup_res.get("deleted_directories", 0))
        + int(extra_cleanup.get("deleted_directories", 0)),
        "freed_bytes": int(cleanup_res.get("freed_bytes", 0)) + int(extra_cleanup.get("freed_bytes", 0)),
        "cleared_db_media_refs": cleared_db_media_refs,
        "deleted_db_events": deleted_db_events,
        "deleted_db_behaviors": deleted_db_behaviors,
    }


def execute_delete_all(
    session: Session,
    *,
    media_root: Path,
    redis: Redis | None,
    rpc: MediaRpcProtocol,
    user: User,
    password: str,
) -> dict[str, Any]:
    if user.role != "admin":
        raise HTTPException(403, "Bạn không có quyền thực hiện thao tác này")
    policy = read_storage_policy(media_root, redis)
    if not bool(policy.get("delete_all_enabled", False)):
        raise HTTPException(409, "Chức năng Delete All đang tắt trong Cài đặt")
    verify_admin_password(user, password)

    cutoff_iso = datetime.now(UTC).isoformat()
    if redis is not None:
        try:
            redis.set(HISTORY_RESET_CUTOFF_REDIS_KEY, cutoff_iso)
        except RedisError as exc:
            raise HTTPException(503, "Không thể đồng bộ mốc đặt lại với Redis") from exc

    media_res = rpc.call("reset_all_media", {"dry_run": False}, timeout=55)

    deleted_deliveries = int(session.execute(delete(AlertDelivery)).rowcount or 0)
    deleted_beh_transitions = int(session.execute(delete(BehaviorHandlingTransition)).rowcount or 0)
    deleted_behaviors = int(session.execute(delete(BehaviorOccurrence)).rowcount or 0)
    deleted_ev_handling = int(session.execute(delete(EventHandlingTransition)).rowcount or 0)
    deleted_ev_transitions = int(session.execute(delete(EventTransition)).rowcount or 0)
    deleted_evidence = int(session.execute(delete(EventEvidence)).rowcount or 0)
    deleted_group_ops = int(session.execute(delete(EventGroupHandlingOperation)).rowcount or 0)

    session.execute(update(Event).values(group_id=None))
    session.execute(update(EventGroup).values(representative_event_id=None, merged_into_id=None))
    deleted_events = int(session.execute(delete(Event)).rowcount or 0)
    deleted_groups = int(session.execute(delete(EventGroup)).rowcount or 0)
    session.commit()

    return {
        "cutoff_at": cutoff_iso,
        "deleted_events": deleted_events,
        "deleted_event_groups": deleted_groups,
        "deleted_behavior_occurrences": deleted_behaviors,
        "deleted_deliveries": deleted_deliveries,
        "deleted_other_rows": (
            deleted_beh_transitions + deleted_ev_handling + deleted_ev_transitions + deleted_evidence + deleted_group_ops
        ),
        "deleted_files": int(media_res.get("deleted_files", 0)),
        "deleted_directories": int(media_res.get("deleted_directories", 0)),
        "freed_bytes": int(media_res.get("freed_bytes", 0)),
    }


def payload_at_or_before_cutoff(payload: dict[str, Any], cutoff_raw: str | bytes | None) -> bool:
    if not cutoff_raw:
        return False
    if isinstance(cutoff_raw, bytes):
        cutoff_raw = cutoff_raw.decode("utf-8", errors="ignore")
    cutoff_dt = parse_iso_timestamp(cutoff_raw)
    if cutoff_dt is None:
        return False
    started_raw = (payload.get("timestamps") or {}).get("started_at") if isinstance(payload.get("timestamps"), dict) else payload.get("started_at")
    started_dt = parse_iso_timestamp(started_raw)
    if started_dt is None:
        return False
    return started_dt <= cutoff_dt

