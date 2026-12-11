"""Allowlisted media directory inspection, pruning, ROI cache cleanup, and policy file helpers."""

from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath
import shutil
import time
from uuid import UUID

EVIDENCE_AREAS = ("events", "behaviors")
CACHE_AREA = "_roi_clips_cache"
PROTECTED_AREAS = frozenset({"bussiness-test", "samples", "demo", "config-snapshots", "live", "live-v2"})
SOURCE_EXCLUDED_DIRS = frozenset({"events", "behaviors", "_roi_clips_cache", "config-snapshots", "live", "live-v2"})
VIDEO_SOURCE_EXTENSIONS = frozenset({".mp4", ".mkv", ".mov", ".avi"})


def load_storage_defaults(root: Path) -> dict:
    path = root / "config" / "storage.yaml"
    return json.loads(path.read_text(encoding="utf-8"))


def policy_file_path(media_root: Path) -> Path:
    return media_root.resolve() / "config-snapshots" / "storage-policy.json"


def read_storage_policy(media_root: Path, root: Path) -> dict:
    defaults = load_storage_defaults(root)
    policy_path = policy_file_path(media_root)
    if not policy_path.is_file():
        return defaults
    try:
        stored = json.loads(policy_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaults
    if not isinstance(stored, dict):
        return defaults
    merged = {**defaults}
    for key in (
        "delete_all_enabled",
        "auto_cleanup_enabled",
        "cleanup_interval_minutes",
        "clip_retention_days",
        "snapshot_retention_days",
        "media_max_gb",
        "history_retention_days",
        "preserve_unhandled",
    ):
        if key in stored:
            merged[key] = stored[key]
    return merged


def write_storage_policy(media_root: Path, root: Path, patch: dict) -> dict:
    merged = {**read_storage_policy(media_root, root), **patch}
    target = policy_file_path(media_root)
    target.parent.mkdir(parents=True, exist_ok=True)
    pending = target.with_name(f"storage-policy-{os.getpid()}.part")
    pending.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pending.replace(target)
    return merged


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


def check_video_source(media_root: Path, relative_path: str) -> dict:
    try:
        target = safe_relative_video_source(media_root, relative_path)
    except ValueError:
        return {"exists": False, "invalid": True, "relative_path": relative_path, "size_bytes": 0}
    if not target.is_file() or target.is_symlink():
        return {"exists": False, "invalid": False, "relative_path": relative_path, "size_bytes": 0}
    try:
        size = int(target.stat().st_size)
    except OSError:
        return {"exists": False, "invalid": False, "relative_path": relative_path, "size_bytes": 0}
    return {"exists": True, "invalid": False, "relative_path": relative_path, "size_bytes": size}


def list_video_sources(media_root: Path, *, limit: int = 500) -> list[dict]:
    root = media_root.resolve()
    if not root.is_dir():
        return []
    items: list[dict] = []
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
    return items[: max(1, limit)]


def _scan_dir_summary(directory: Path | str) -> tuple[int, int, int, int]:
    """Single-pass os.scandir directory summary returning (bytes, files, mp4_clips, jpg_snapshots)."""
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


def _is_uuid_dirname(name: str) -> bool:
    try:
        UUID(name)
        return True
    except ValueError:
        return False


def scan_media_stats(
    media_root: Path,
    *,
    known_event_ids: set[str],
    known_behavior_ids: set[str],
    grace_seconds: int = 120,
    now_ts: float | None = None,
    sample_subjects: list[tuple[str, str]] | None = None,
) -> dict:
    root = media_root.resolve()
    now = now_ts if now_ts is not None else time.time()
    areas: dict[str, dict[str, int]] = {}
    orphan_event_ids: list[str] = []
    orphan_behavior_ids: list[str] = []
    orphan_bytes = 0
    total_clips = 0
    total_snapshots = 0

    sample_lookup: dict[tuple[str, str], str] = {}
    sample_sizes: dict[str, int] = {}
    for stype, sid in (sample_subjects or [])[:50]:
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
        known = known_event_ids if area == "events" else known_behavior_ids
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
                        child_bytes, child_files, c_clips, c_snaps = _scan_dir_summary(child.path)
                        area_bytes += child_bytes
                        area_files += child_files
                        total_clips += c_clips
                        total_snapshots += c_snaps
                        sample_key = sample_lookup.get((area, child.name))
                        if sample_key is not None:
                            sample_sizes[sample_key] = child_bytes
                        if child.name not in known and _is_uuid_dirname(child.name):
                            try:
                                age = now - child.stat(follow_symlinks=False).st_mtime
                            except OSError:
                                age = 0
                            if age >= grace_seconds:
                                orphans_out.append(child.name)
                                orphan_bytes += child_bytes
            except OSError:
                pass
        areas[area] = {"bytes": area_bytes, "files": area_files}

    cache_bytes, cache_files = _dir_stats(root / CACHE_AREA)
    areas[CACHE_AREA] = {"bytes": cache_bytes, "files": cache_files}

    return {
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
    }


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
    b, f = _dir_stats(path)
    if not dry_run:
        shutil.rmtree(path, ignore_errors=True)
    return f, 1, b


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


def delete_single_media(
    media_root: Path,
    *,
    subject_type: str,
    subject_id: str,
    include_snapshots: bool = False,
    dry_run: bool = False,
) -> dict:
    if subject_type not in ("security_event", "behavior_occurrence") or not _is_uuid_dirname(subject_id):
        raise ValueError("Invalid subject for media deletion")
    area = "events" if subject_type == "security_event" else "behaviors"
    root = media_root.resolve()
    subject_dir = safe_relative_media_path(root, f"{area}/{subject_id}")

    deleted_files = 0
    deleted_dirs = 0
    freed_bytes = 0

    df, db = _prune_roi_cache_for_subject(root, subject_type, subject_id, dry_run=dry_run)
    deleted_files += df
    freed_bytes += db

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

    return {
        "deleted_files": deleted_files,
        "deleted_directories": deleted_dirs,
        "freed_bytes": freed_bytes,
    }


def apply_cleanup_plan(
    media_root: Path,
    *,
    dry_run: bool,
    orphan_event_ids: list[str] = (),
    orphan_behavior_ids: list[str] = (),
    delete_dirs: list[tuple[str, str]] = (),
    delete_files: list[str] = (),
    wipe_roi_cache: bool = False,
    wipe_videos_except: dict[str, list[str]] | None = None,
    wipe_all_except: dict[str, list[str]] | None = None,
) -> dict:
    root = media_root.resolve()
    deleted_files = 0
    deleted_dirs = 0
    freed_bytes = 0

    for area, ids in (("events", orphan_event_ids), ("behaviors", orphan_behavior_ids)):
        for item_id in ids:
            if not _is_uuid_dirname(item_id):
                continue
            target = safe_relative_media_path(root, f"{area}/{item_id}")
            f, d, b = _remove_dir_tree(target, dry_run=dry_run)
            deleted_files += f
            deleted_dirs += d
            freed_bytes += b

    for area, item_id in delete_dirs:
        if area not in EVIDENCE_AREAS or not _is_uuid_dirname(item_id):
            continue
        target = safe_relative_media_path(root, f"{area}/{item_id}")
        f, d, b = _remove_dir_tree(target, dry_run=dry_run)
        deleted_files += f
        deleted_dirs += d
        freed_bytes += b
        subject_type = "security_event" if area == "events" else "behavior_occurrence"
        cf, cb = _prune_roi_cache_for_subject(root, subject_type, item_id, dry_run=dry_run)
        deleted_files += cf
        freed_bytes += cb

    for rel in delete_files:
        target = safe_relative_media_path(root, rel)
        f, b = _remove_file_if_present(target, dry_run=dry_run)
        deleted_files += f
        freed_bytes += b
        parts = PurePosixPath(rel).parts
        if len(parts) >= 2 and parts[0] in EVIDENCE_AREAS and _is_uuid_dirname(parts[1]) and target.suffix.lower() == ".mp4":
            subject_type = "security_event" if parts[0] == "events" else "behavior_occurrence"
            cf, cb = _prune_roi_cache_for_subject(root, subject_type, parts[1], dry_run=dry_run)
            deleted_files += cf
            freed_bytes += cb

    if wipe_videos_except is not None:
        for area in EVIDENCE_AREAS:
            keep = set(wipe_videos_except.get(area) or ())
            area_dir = root / area
            if not area_dir.is_dir():
                continue
            for child in area_dir.iterdir():
                if child.is_symlink() or not child.is_dir() or child.name in keep:
                    continue
                for file_item in child.iterdir():
                    if file_item.is_file() and not file_item.is_symlink() and file_item.suffix.lower() == ".mp4":
                        f, b = _remove_file_if_present(file_item, dry_run=dry_run)
                        deleted_files += f
                        freed_bytes += b

    if wipe_all_except is not None:
        for area in EVIDENCE_AREAS:
            keep = set(wipe_all_except.get(area) or ())
            area_dir = root / area
            if not area_dir.is_dir():
                continue
            for child in area_dir.iterdir():
                if child.is_symlink() or not child.is_dir() or child.name in keep:
                    continue
                f, d, b = _remove_dir_tree(child, dry_run=dry_run)
                deleted_files += f
                deleted_dirs += d
                freed_bytes += b

    if wipe_roi_cache:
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

    return {
        "deleted_files": deleted_files,
        "deleted_directories": deleted_dirs,
        "freed_bytes": freed_bytes,
    }


def wipe_all_evidence_media(media_root: Path, *, dry_run: bool = False) -> dict:
    root = media_root.resolve()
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
    return {
        "deleted_files": deleted_files,
        "deleted_directories": deleted_dirs,
        "freed_bytes": freed_bytes,
    }
