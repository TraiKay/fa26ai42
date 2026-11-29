import json
from itertools import count
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest

from app import runtime
from app.pipeline import AIPipeline
from app.tracking.track_state_manager import PersonMotoRules, TrackStateManager
from app.video.source import FramePacket
from app.zones.zone_manager import ZoneManager


@pytest.mark.parametrize("replay_enabled", [False, True])
def test_overloaded_live_replay_consumes_latest_due_frame_at_eof(
    monkeypatch, tmp_path, capsys, replay_enabled
):
    project = Path(__file__).resolve().parents[3]
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    for name in ("ai.yaml", "events.yaml", "behaviors.yaml"):
        (config_dir / name).write_bytes((project / "config" / name).read_bytes())
    for key, value in {
        "ENABLE_BEHAVIOR_TRACKING": "1",
        "ENABLE_BEHAVIOR_OUTPUT": "1",
        "SIMULATE_VIDEO_LOOP": str(int(replay_enabled)),
        "VIDEO_ROOT": str(tmp_path),
        "MEDIA_ROOT": str(tmp_path / "media"),
        "REDIS_EVENT_STREAM": "test-events",
        "REDIS_LIVE_FRAME_PREFIX": "test-live",
        "LIVE_FRAME_MAX_PUBLISH_FPS": "100",
    }.items():
        monkeypatch.setenv(key, value)

    processing_first = Event()
    source_finished = Event()
    frame = np.zeros((64, 64, 3), np.uint8)
    packets = iter(FramePacket(frame, index, (index - 1) * 0.04) for index in range(1, 8))
    processed = []
    read_count = 0

    def read():
        nonlocal read_count
        read_count += 1
        if read_count == 2:
            assert processing_first.wait(2)
        packet = next(packets, None)
        if packet is None:
            source_finished.set()
        return packet

    capture = SimpleNamespace(read=read, close=Event().set, fps=25)
    monkeypatch.setattr(runtime, "MP4VideoSource", lambda _: capture)

    def build(config, _root, *, recovery):
        state = TrackStateManager(
            class_names=config.class_names, class_groups=config.class_groups,
            class_vote_window=3, id_recovery_window_frames=3, id_recovery_iou_threshold=0.3,
            id_recovery_distance_pixels=20, person_moto_rules=PersonMotoRules(False, 80, 0.3, 2, 2),
            **recovery,
        )
        person = SimpleNamespace(track_id=1, bbox=(10, 10, 32, 48), confidence=0.9, class_id=3)
        original = AIPipeline(SimpleNamespace(detect=lambda _: []), SimpleNamespace(update=lambda *_: [person]),
                              state, ZoneManager([]))

        def process(image, *, frame_number, **kwargs):
            processed.append(frame_number)
            if frame_number == 1:
                processing_first.set()
                source_finished.wait(0.65)
            return original.process_frame(image, frame_number=frame_number, **kwargs)

        return SimpleNamespace(process_frame=process)

    monkeypatch.setattr(runtime, "build_pipeline", build)
    publisher = runtime.LiveFramePublisher
    publish_clock = count()
    monkeypatch.setattr(
        runtime, "LiveFramePublisher",
        lambda *args, **kwargs: publisher(*args, **kwargs, clock=publish_clock.__next__),
    )
    camera_id = str(uuid4())
    camera = {"public_id": camera_id, "source_type": "file", "source_uri": "fixture.mp4", "rois": []}
    overrides = [{"scope": "camera", "scope_public_id": camera_id,
                  "config": {"behaviors": {"presence": {"threshold_seconds": 0.2}}}}]
    live, events = [], []
    sink = SimpleNamespace(
        set=lambda key, value, **kw: live.append((key, json.loads(value))),
        xadd=lambda _, fields: events.append(json.loads(fields["payload"])),
    )
    assert runtime.run_camera(sink, camera, overrides, Event(), tmp_path) == "eof"
    assert processed == ([1, 7] if replay_enabled else list(range(1, 8)))
    assert [row["lifecycle"] for row in events] == ["start", "end"]
    assert len({row["occurrence_id"] for row in events}) == 1
    assert events[0]["observed_duration_ms"] == (240 if replay_enabled else 200)
    assert events[-1]["observed_duration_ms"] == 240
    replay_frames = [row["frame_sequence"] for key, row in live if key.startswith("test-live-v2:")]
    assert replay_frames[0] == 1
    if replay_enabled:
        assert replay_frames == [1, 7]
    rates = [
        json.loads(line) for line in capsys.readouterr().err.splitlines()
        if line.startswith('{"event": "frame_rates"')
    ]
    assert rates[-1]["skipped_frames"] == (5 if replay_enabled else 0)
