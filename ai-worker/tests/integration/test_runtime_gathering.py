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


class FastReplay(Event):
    def wait(self, timeout=None):
        return self.is_set()


@pytest.mark.parametrize(("enable", "threshold", "walking"), [
    (None, 30, False), (True, 30, False), (True, 4, False), (True, 4, True),
])
def test_gathering_runtime_uses_camera_settings_and_observed_person_tracks(tmp_path, monkeypatch,
                                                                        enable, threshold, walking):
    project = Path(__file__).resolve().parents[3]
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    for name in ("ai.yaml", "events.yaml", "behaviors.yaml"):
        (config_dir / name).write_bytes((project / "config" / name).read_bytes())
    camera_id = str(uuid4())
    camera = {"public_id": camera_id, "source_type": "file", "source_uri": "fixture.mp4", "secret_ref": None, "rois": []}
    overrides = [] if enable is None else [{
        "scope": "camera", "scope_public_id": camera_id,
        "config": {"behaviors": {"gathering": {"enabled": enable, "threshold_seconds": threshold}}},
    }]
    image = np.zeros((200, 200, 3), dtype=np.uint8)
    sequence = 0

    def read():
        nonlocal sequence
        sequence += 1
        if sequence <= 137:
            return FramePacket(image, sequence, (sequence-1)/4)
        return None

    def pipeline(config, _root, *, recovery):
        state = TrackStateManager(
            class_names=config.class_names, class_groups=config.class_groups, class_vote_window=3,
            id_recovery_window_frames=3, id_recovery_iou_threshold=0.3, id_recovery_distance_pixels=20,
            person_moto_rules=PersonMotoRules(True, 80, 0.3, 2, 2), **recovery,
        )

        def tracks(*_):
            offset = (sequence-1)*0.76 if walking else 0
            objects = [SimpleNamespace(track_id=i, class_id=3, bbox=(x-6+offset, 52, x+6+offset, 95), confidence=0.96)
                       for i, x in enumerate((42, 55, 73), start=1)]
            objects.append(SimpleNamespace(track_id=4, class_id=0,
                                           bbox=(35+offset, 75, 55+offset, 105), confidence=0.96))
            return objects

        return AIPipeline(SimpleNamespace(detect=lambda _: []), SimpleNamespace(update=tracks), state, ZoneManager([]))

    monkeypatch.setattr(runtime, "MP4VideoSource", lambda _: SimpleNamespace(read=read, close=lambda: None))
    monkeypatch.setattr(runtime, "build_pipeline", pipeline)
    publisher, ticks = runtime.LiveFramePublisher, count()
    monkeypatch.setattr(runtime, "LiveFramePublisher",
                        lambda *args, **kwargs: publisher(*args, clock=lambda: next(ticks)/4, **kwargs))
    for key, value in {
        "ENABLE_BEHAVIOR_TRACKING": "1", "VIDEO_ROOT": str(tmp_path), "MEDIA_ROOT": str(tmp_path / "media"),
        "REDIS_EVENT_STREAM": "test-events", "REDIS_LIVE_FRAME_PREFIX": "test-live",
    }.items():
        monkeypatch.setenv(key, value)
    live, frames = [], []
    sink = SimpleNamespace(set=lambda _, value: live.append(json.loads(value)),
                           xadd=lambda *_: pytest.fail("A whole-frame gathering must not use security-event v1"))
    assert runtime.run_camera(sink, camera, overrides, FastReplay(), tmp_path,
                              gathering_observer=lambda session, packet, result: frames.append((session, packet, result))) == "eof"
    assert live[0]["schema_version"] == "1.0.0" and "behaviors" not in live[0]
    assert any(obj["semantic_class"] == "person_moto" for obj in live[10]["objects"])
    starts = [(session, packet, result.started[0]) for session, packet, result in frames if result.started]
    if not enable or walking:
        assert not starts and not any(result.visible for _, _, result in frames)
        return
    assert len(starts) == 1
    session, packet, signal = starts[0]
    assert str(session) == live[0]["camera_session_id"]
    assert packet.frame_number == (threshold+3)*4+1 and signal.duration_ms == threshold*1000
    assert signal.person_track_ids == (1, 2, 3) and signal.bbox == (36, 52, 79, 95)
    ended = frames[-1][2].ended[0]
    assert ended.group_id == signal.group_id and ended.occurrence_id == signal.occurrence_id
    assert ended.duration_ms == 31000 and ended.end_reason == "source_ended"
