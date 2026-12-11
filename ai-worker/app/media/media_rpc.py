"""Redis RPC worker inside AI worker handling RW media export and cleanup commands."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Callable

from app.media.roi_clip_exporter import export_roi_annotated_clip
from app.media.storage_ops import (
    apply_cleanup_plan,
    check_video_source,
    delete_single_media,
    list_video_sources,
    load_storage_defaults,
    scan_media_stats,
    wipe_all_evidence_media,
    write_storage_policy,
)

logger = logging.getLogger(__name__)
MEDIA_RPC_QUEUE = "media-rpc-queue-v1"


def handle_media_rpc_payload(
    raw: str,
    *,
    media_root: Path,
    root: Path,
    reset_sessions: Callable[[], None] | None = None,
) -> tuple[str | None, dict]:
    try:
        req = json.loads(raw)
        reply_key = req.get("reply_key")
        action = req.get("action")
    except (ValueError, TypeError, AttributeError):
        return None, {"ok": False, "error": "invalid_request"}

    try:
        if action == "export_roi_clip":
            defaults = load_storage_defaults(root)
            rel = export_roi_annotated_clip(
                media_root,
                source_rel_path=str(req["source_rel_path"]),
                subject_type=str(req["subject_type"]),
                subject_id=str(req["subject_id"]),
                rois=list(req.get("rois") or []),
                highlight_roi_id=req.get("highlight_roi_id"),
                roi_cfg=defaults.get("roi_export"),
            )
            return reply_key, {"ok": True, "relative_path": rel}

        if action == "stats":
            stats = scan_media_stats(
                media_root,
                known_event_ids=set(req.get("known_event_ids") or []),
                known_behavior_ids=set(req.get("known_behavior_ids") or []),
                grace_seconds=int(req.get("grace_seconds", 120)),
                sample_subjects=[tuple(pair) for pair in (req.get("sample_subjects") or []) if len(pair) == 2],
            )
            return reply_key, {"ok": True, "stats": stats}

        if action == "list_media_sources":
            limit = int(req.get("limit", 500))
            return reply_key, {"ok": True, "media_root": str(media_root), "items": list_video_sources(media_root, limit=limit)}

        if action == "check_media_source":
            source_rel = str(req.get("source_rel_path") or "")
            return reply_key, {"ok": True, **check_video_source(media_root, source_rel)}

        if action == "write_policy":
            policy = write_storage_policy(media_root, root, dict(req.get("patch") or {}))
            return reply_key, {"ok": True, "policy": policy}

        if action == "delete_single":
            result = delete_single_media(
                media_root,
                subject_type=str(req["subject_type"]),
                subject_id=str(req["subject_id"]),
                include_snapshots=bool(req.get("include_snapshots", False)),
                dry_run=bool(req.get("dry_run", False)),
            )
            return reply_key, {"ok": True, **result}

        if action == "cleanup":
            result = apply_cleanup_plan(
                media_root,
                dry_run=bool(req.get("dry_run", False)),
                orphan_event_ids=list(req.get("orphan_event_ids") or []),
                orphan_behavior_ids=list(req.get("orphan_behavior_ids") or []),
                delete_dirs=[tuple(pair) for pair in (req.get("delete_dirs") or [])],
                delete_files=list(req.get("delete_files") or []),
                wipe_roi_cache=bool(req.get("wipe_roi_cache", False)),
                wipe_videos_except=req.get("wipe_videos_except"),
                wipe_all_except=req.get("wipe_all_except"),
            )
            return reply_key, {"ok": True, **result}

        if action == "reset_all_media":
            dry_run = bool(req.get("dry_run", False))
            if not dry_run and reset_sessions is not None:
                reset_sessions()
            result = wipe_all_evidence_media(media_root, dry_run=dry_run)
            return reply_key, {"ok": True, **result}

        return reply_key, {"ok": False, "error": "unknown_action"}
    except FileNotFoundError as exc:
        return reply_key, {"ok": False, "error": "not_found", "detail": str(exc)}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Media RPC action=%s failed: %s", action, exc)
        return reply_key, {"ok": False, "error": "failed", "detail": str(exc)}


def poll_media_rpc_once(
    redis,
    *,
    media_root: Path,
    root: Path,
    reset_sessions: Callable[[], None] | None = None,
    timeout: int = 2,
) -> bool:
    if hasattr(redis, "set"):
        redis.set("media-rpc-online-v1", "1", ex=60)
    popped = redis.blpop(MEDIA_RPC_QUEUE, timeout=timeout)
    if not popped:
        return False
    _, raw = popped
    reply_key, response = handle_media_rpc_payload(
        raw, media_root=media_root, root=root, reset_sessions=reset_sessions
    )
    if reply_key:
        redis.rpush(reply_key, json.dumps(response, ensure_ascii=False))
        redis.expire(reply_key, 120)
    return True
