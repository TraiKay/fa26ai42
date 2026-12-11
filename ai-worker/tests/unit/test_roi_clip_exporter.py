from __future__ import annotations

from io import BytesIO
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import cv2
import numpy as np
import pytest

from app.media import browser_clip_writer as writer_module
from app.media.roi_clip_exporter import _draw_rois_on_frame, export_roi_annotated_clip, prune_expired_roi_cache


class _FakePipe(BytesIO):
    def close(self):
        self.closed_by_writer = True


def _write_test_source_clip(target: Path, frames: int = 3, width: int = 64, height: int = 48) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    vw = cv2.VideoWriter(str(target), fourcc, 5.0, (width, height))
    assert vw.isOpened()
    for idx in range(frames):
        frame = np.full((height, width, 3), 20 + idx * 10, dtype=np.uint8)
        vw.write(frame)
    vw.release()


def _install_fake_ffmpeg_writer(monkeypatch):
    def popen(arguments, **kwargs):
        target = Path(arguments[-1])
        target.write_bytes(b"ftyp-roi-encoded")
        stdin = _FakePipe()
        proc = SimpleNamespace(stdin=stdin, wait=lambda timeout=None: 0, kill=lambda: None, arguments=arguments)
        return proc

    monkeypatch.setattr(writer_module, "WINDOWS_NATIVE_H264", False)
    monkeypatch.setattr(writer_module.subprocess, "Popen", popen)


def test_draw_rois_on_frame_supports_normalized_pixel_and_highlight():
    base = np.zeros((100, 200, 3), dtype=np.uint8)
    rois = [
        {
            "public_id": "roi-1",
            "name": "Cổng chính",
            "rule_type": "intrusion",
            "enabled": True,
            "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
            "polygon": [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5], [0.1, 0.5]],
        },
        {
            "public_id": "roi-2",
            "name": "Cấm xe",
            "rule_type": "restricted_area",
            "enabled": True,
            "coordinate_space": {"mode": "pixel", "width": 200, "height": 100},
            "polygon": [[120, 20], [180, 20], [180, 80]],
        },
        {
            "public_id": "roi-off",
            "name": "Tắt",
            "rule_type": "loitering",
            "enabled": False,
            "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
            "polygon": [[0.6, 0.6], [0.9, 0.6], [0.9, 0.9]],
        },
    ]
    drawn = _draw_rois_on_frame(
        base,
        rois,
        highlight_roi_id="roi-1",
        roi_cfg={"line_thickness": 2, "fill_opacity": 0.2, "font_scale": 0.5, "colors_bgr": {"intrusion": [0, 200, 255]}},
    )
    assert drawn.shape == base.shape
    assert np.any(drawn[30, 50] != 0)
    assert np.any(drawn[40, 150] != 0)
    # Disabled ROI must not paint bottom-right corner
    assert np.all(drawn[85, 175] == 0)
    # Input frame itself was not mutated
    assert np.all(base == 0)


def test_export_roi_annotated_clip_caches_prunes_and_validates(tmp_path: Path, monkeypatch):
    _install_fake_ffmpeg_writer(monkeypatch)
    media_root = tmp_path / "media"
    eid = str(uuid4())
    source_rel = f"events/{eid}/clip.mp4"
    _write_test_source_clip(media_root / source_rel)

    rois = [
        {
            "public_id": "roi-a",
            "name": "San",
            "rule_type": "intrusion",
            "enabled": True,
            "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
            "polygon": [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]],
        }
    ]
    cfg = {"cache_ttl_seconds": 3600, "line_thickness": 2, "fill_opacity": 0.14}
    now = 1_700_000_000.0

    # Stale cache from another task must be pruned before creating the new cache entry
    stale_cache = media_root / "_roi_clips_cache" / "security_event" / f"{eid}_old.mp4"
    stale_cache.parent.mkdir(parents=True, exist_ok=True)
    stale_cache.write_bytes(b"stale")
    os.utime(stale_cache, (now - 4000, now - 4000))

    rel1 = export_roi_annotated_clip(
        media_root,
        source_rel_path=source_rel,
        subject_type="security_event",
        subject_id=eid,
        rois=rois,
        highlight_roi_id="roi-a",
        roi_cfg=cfg,
        now_ts=now,
    )
    cached_file = media_root / rel1
    assert cached_file.is_file()
    assert not stale_cache.exists()
    assert prune_expired_roi_cache(media_root, 3600, now_ts=now) == 0

    # Cache hit skips opening VideoCapture
    def fail_capture(_):
        raise AssertionError("Expected cache hit without re-encoding")

    monkeypatch.setattr(cv2, "VideoCapture", fail_capture)
    rel2 = export_roi_annotated_clip(
        media_root,
        source_rel_path=source_rel,
        subject_type="security_event",
        subject_id=eid,
        rois=rois,
        highlight_roi_id="roi-a",
        roi_cfg=cfg,
        now_ts=now + 60,
    )
    assert rel2 == rel1


def test_export_roi_annotated_clip_error_cases(tmp_path: Path):
    media_root = tmp_path / "media"
    media_root.mkdir(parents=True)
    eid = str(uuid4())
    with pytest.raises(ValueError):
        export_roi_annotated_clip(
            media_root,
            source_rel_path=f"events/{eid}/clip.mp4",
            subject_type="unknown_type",
            subject_id=eid,
            rois=[],
        )
    with pytest.raises(FileNotFoundError):
        export_roi_annotated_clip(
            media_root,
            source_rel_path=f"events/{eid}/clip.mp4",
            subject_type="security_event",
            subject_id=eid,
            rois=[],
        )


def test_draw_rois_on_frame_ignores_system_full_frame_rois():
    base = np.zeros((60, 80, 3), dtype=np.uint8)
    sys_rois = [
        {
            "public_id": "sys-roi",
            "name": "__system__:full_frame:person_near_moto",
            "system_rule": "person_near_moto",
            "rule_type": "behavior_only",
            "enabled": True,
            "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
            "polygon": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        }
    ]
    drawn = _draw_rois_on_frame(base, sys_rois, highlight_roi_id="sys-roi", roi_cfg={"fill_opacity": 0.2})
    assert np.all(drawn == 0)

