from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.media import evidence_manager
from app.config.events_config import load_events_config
from app.events.security_event_engine import EventTransition
from app.media.evidence_manager import EvidenceManager


REUSE_PROJECT_ROOT = Path(__file__).resolve().parents[3]
CAMERA_ID = "018f479c-d3dc-7a14-9364-f11e0fc51ea1"
EVENT_ID = "018f47a2-8f43-7f2a-8c4e-6f10d27a8b21"


def transition(lifecycle: str, occurred_at: float) -> EventTransition:
    payload = {
        "event_id": EVENT_ID,
        "camera_id": CAMERA_ID,
        "lifecycle": lifecycle,
        "object": {"bbox": {"x1": 10.0, "y1": 10.0, "x2": 70.0, "y2": 70.0}},
        "media": {"snapshot_path": None, "clip_path": None},
        "attributes": {"source_timestamp": occurred_at},
    }
    return EventTransition(payload)


def test_snapshot_and_clip_include_configured_pre_and_post_frames(tmp_path: Path) -> None:
    config = load_events_config(REUSE_PROJECT_ROOT / "config" / "events.yaml")
    media = replace(
        config.media,
        pre_event_seconds=1,
        post_event_seconds=1,
        relative_root=Path("media/events"),
    )
    manager = EvidenceManager(tmp_path, media, source_fps=2)

    for index, timestamp in enumerate((0.0, 0.5, 1.0)):
        manager.observe_frame(CAMERA_ID, timestamp, np.full((80, 80, 3), index * 20, np.uint8))
    started = manager.handle_transition(transition("start", 1.0))

    assert started.payload["media"]["snapshot_path"].startswith("media/events/")
    assert (tmp_path / started.payload["media"]["snapshot_path"]).is_file()
    assert started.payload["media"]["clip_path"] is None

    manager.observe_frame(CAMERA_ID, 1.5, np.full((80, 80, 3), 60, np.uint8))
    manager.observe_frame(CAMERA_ID, 2.0, np.full((80, 80, 3), 80, np.uint8))
    ended = manager.handle_transition(transition("end", 2.0))
    clip_path = tmp_path / ended.payload["media"]["clip_path"]
    assert not clip_path.exists()

    manager.observe_frame(CAMERA_ID, 2.5, np.full((80, 80, 3), 100, np.uint8))
    manager.observe_frame(CAMERA_ID, 3.0, np.full((80, 80, 3), 120, np.uint8))

    assert clip_path.is_file()
    capture = cv2.VideoCapture(str(clip_path))
    assert capture.isOpened()
    assert int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) == 7
    capture.release()


def test_snapshot_only_events_leave_no_frame_history_after_end(tmp_path):
    config = load_events_config(REUSE_PROJECT_ROOT / "config" / "events.yaml")
    manager = EvidenceManager(tmp_path, replace(config.media, clip_enabled=False), source_fps=20)
    frame = np.zeros((80, 80, 3), np.uint8)
    manager.observe_frame(CAMERA_ID, 0, frame)
    started = manager.handle_transition(transition("start", 0)).payload
    for index in range(1, 101):
        manager.observe_frame(CAMERA_ID, index / 20, frame)
    updated = manager.handle_transition(transition("update", 5)).payload
    ended = manager.handle_transition(transition("end", 5)).payload

    assert updated["media"] == ended["media"] == started["media"]
    assert updated["attributes"]["evidence"] == ended["attributes"]["evidence"] == started["attributes"]["evidence"]
    assert not manager._active
    assert len(manager._buffers[CAMERA_ID]) == 1


def test_replay_clip_keeps_sampled_timeline_with_fewer_frames(tmp_path, monkeypatch):
    config = load_events_config(REUSE_PROJECT_ROOT / "config" / "events.yaml")
    saved = []

    class Writer:
        def __init__(self, root, path, size, fps):
            self.fps = fps
            self.frames = 0

        def write(self, frame):
            self.frames += 1

        def close(self):
            saved.append((self.frames, self.fps))

    monkeypatch.setattr(evidence_manager, "BrowserClipWriter", Writer)
    manager = EvidenceManager(
        tmp_path, replace(config.media, post_event_seconds=0), source_fps=20, sampled_replay=True
    )
    frame = np.zeros((80, 80, 3), np.uint8)
    manager.observe_frame(CAMERA_ID, 0, frame)
    manager.handle_transition(transition("start", 0))
    manager.observe_frame(CAMERA_ID, 0.4, frame)
    manager.observe_frame(CAMERA_ID, 0.85, frame)
    manager.handle_transition(transition("end", 0.85))
    count, fps = saved[0]
    assert count == 3
    assert count / fps == pytest.approx(0.9)


def test_ring_buffer_drops_frames_older_than_pre_event_window(tmp_path: Path) -> None:
    config = load_events_config(REUSE_PROJECT_ROOT / "config" / "events.yaml")
    media = replace(
        config.media,
        pre_event_seconds=1,
        post_event_seconds=0,
        relative_root=Path("media/events"),
    )
    manager = EvidenceManager(tmp_path, media, source_fps=2)
    for timestamp in (0.0, 0.5, 1.0, 1.5, 2.0):
        manager.observe_frame(CAMERA_ID, timestamp, np.zeros((80, 80, 3), np.uint8))
    manager.handle_transition(transition("start", 2.0))
    ended = manager.handle_transition(transition("end", 2.0))

    clip_path = tmp_path / ended.payload["media"]["clip_path"]
    capture = cv2.VideoCapture(str(clip_path))
    assert capture.isOpened()
    assert int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) == 3
    capture.release()
