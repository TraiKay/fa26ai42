"""Render ROI polygons onto evidence MP4 clips in a bounded temporary cache."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import time

from app.media.browser_clip_writer import BrowserClipWriter
from app.media.storage_ops import CACHE_AREA, safe_relative_media_path


def _is_visible_roi(roi: dict) -> bool:
    return (
        bool(roi.get("enabled"))
        and roi.get("system_rule") is None
        and not str(roi.get("name") or "").strip().startswith("__system__:")
    )


def _roi_cache_key(source_rel: str, rois: list[dict], highlight_roi_id: str | None, roi_cfg: dict) -> str:
    payload = {
        "source": source_rel,
        "highlight": highlight_roi_id,
        "cfg": roi_cfg,
        "rois": [
            {
                "id": roi.get("public_id"),
                "name": roi.get("name"),
                "rule_type": roi.get("rule_type"),
                "coord": roi.get("coordinate_space"),
                "poly": roi.get("polygon"),
            }
            for roi in rois
            if _is_visible_roi(roi)
        ],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]


def prune_expired_roi_cache(media_root: Path, ttl_seconds: int, *, now_ts: float | None = None) -> int:
    cache_dir = media_root.resolve() / CACHE_AREA
    if not cache_dir.is_dir():
        return 0
    now = now_ts if now_ts is not None else time.time()
    removed = 0
    for item in cache_dir.rglob("*.mp4"):
        if not item.is_file() or item.is_symlink():
            continue
        try:
            if now - item.stat().st_mtime > ttl_seconds:
                item.unlink(missing_ok=True)
                removed += 1
        except OSError:
            continue
    return removed


def _draw_rois_on_frame(frame, rois: list[dict], highlight_roi_id: str | None, roi_cfg: dict):
    import cv2
    import numpy as np

    active = [roi for roi in rois if _is_visible_roi(roi) and isinstance(roi.get("polygon"), list) and len(roi["polygon"]) >= 3]
    if not active:
        return frame

    height, width = frame.shape[:2]
    output = frame.copy()
    overlay = output.copy()
    thickness_base = int(roi_cfg.get("line_thickness", 2))
    fill_opacity = float(roi_cfg.get("fill_opacity", 0.14))
    font_scale = float(roi_cfg.get("font_scale", 0.55))
    colors = roi_cfg.get("colors_bgr", {})

    for roi in active:
        coord = roi.get("coordinate_space") or {}
        mode = coord.get("mode", "normalized")
        rw = float(coord.get("width") or 1)
        rh = float(coord.get("height") or 1)
        sx = width if mode == "normalized" else width / rw
        sy = height if mode == "normalized" else height / rh
        pts = np.array([[round(float(x) * sx), round(float(y) * sy)] for x, y in roi["polygon"]], dtype=np.int32).reshape((-1, 1, 2))
        rule = str(roi.get("rule_type", "intrusion"))
        raw_color = colors.get(rule, [79, 211, 255])
        color = (int(raw_color[0]), int(raw_color[1]), int(raw_color[2]))
        highlighted = highlight_roi_id is not None and str(roi.get("public_id")) == str(highlight_roi_id)
        cv2.fillPoly(overlay, [pts], color)
        cv2.polylines(output, [pts], True, color, thickness_base + 1 if highlighted else thickness_base)

        anchor_x = int(pts[0][0][0])
        anchor_y = max(18, int(pts[0][0][1]) - 6)
        label = str(roi.get("name") or rule)
        cv2.putText(output, label, (anchor_x, anchor_y), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255), 3, cv2.LINE_AA)
        cv2.putText(output, label, (anchor_x, anchor_y), cv2.FONT_HERSHEY_SIMPLEX, font_scale, color, 1, cv2.LINE_AA)

    if fill_opacity > 0:
        cv2.addWeighted(overlay, fill_opacity, output, 1.0 - fill_opacity, 0.0, output)
    return output


def export_roi_annotated_clip(
    media_root: Path,
    *,
    source_rel_path: str,
    subject_type: str,
    subject_id: str,
    rois: list[dict],
    highlight_roi_id: str | None = None,
    roi_cfg: dict | None = None,
    now_ts: float | None = None,
) -> str:
    import cv2

    if subject_type not in ("security_event", "behavior_occurrence"):
        raise ValueError("Unsupported subject type")
    cfg = roi_cfg or {}
    ttl = int(cfg.get("cache_ttl_seconds", 3600))
    now = now_ts if now_ts is not None else time.time()
    prune_expired_roi_cache(media_root, ttl, now_ts=now)

    root = media_root.resolve()
    source_path = safe_relative_media_path(root, source_rel_path)
    if not source_path.is_file():
        raise FileNotFoundError("Source evidence clip not found")

    key = _roi_cache_key(source_rel_path, rois, highlight_roi_id, cfg)
    cache_rel = f"{CACHE_AREA}/{subject_type}/{subject_id}_{key}.mp4"
    cache_path = safe_relative_media_path(root, cache_rel)
    if cache_path.is_file() and (now - cache_path.stat().st_mtime) <= ttl:
        return cache_rel

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    pending_path = cache_path.with_name(cache_path.stem + ".part.mp4")
    if cache_path.exists():
        cache_path.unlink(missing_ok=True)
    if pending_path.exists():
        pending_path.unlink(missing_ok=True)

    capture = cv2.VideoCapture(str(source_path))
    if not capture.isOpened():
        raise OSError("Could not open source clip")

    writer = None
    closed = False
    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        if fps <= 0:
            fps = 4.0
        ok, first = capture.read()
        if not ok or first is None:
            raise ValueError("Source clip contains no readable frames")
        height, width = first.shape[:2]
        writer = BrowserClipWriter(root, cache_rel, (width, height), fps)
        writer.write(_draw_rois_on_frame(first, rois, highlight_roi_id, cfg))
        while True:
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            if frame.shape[:2] != (height, width):
                frame = cv2.resize(frame, (width, height))
            writer.write(_draw_rois_on_frame(frame, rois, highlight_roi_id, cfg))
        writer.close()
        closed = True
        return cache_rel
    finally:
        capture.release()
        if writer is not None and not closed:
            try:
                writer.close(publish=False)
            except OSError:
                pass
            pending_path.unlink(missing_ok=True)
