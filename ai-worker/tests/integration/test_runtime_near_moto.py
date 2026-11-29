from datetime import datetime, timezone
from itertools import count
import json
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


@pytest.mark.parametrize(("enabled", "roi_enabled", "hour", "expected"), [
    (True, True, 16, True), (False, True, 16, False), (True, False, 16, False), (True, True, 15, False),
])
def test_camera_run_uses_rule_roi_and_capture_time(tmp_path, monkeypatch, enabled, roi_enabled, hour, expected):
    project = Path(__file__).resolve().parents[3]
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    for name in ("ai.yaml", "events.yaml", "behaviors.yaml"):
        (config_dir / name).write_bytes((project / "config" / name).read_bytes())
    camera_id, roi_id = str(uuid4()), str(uuid4())
    camera = {"public_id": camera_id, "source_type": "file", "source_uri": "fixture.mp4", "secret_ref": None,
              "rois": [{"public_id": roi_id, "name": "Bãi xe", "rule_type": "restricted", "enabled": roi_enabled,
                        "polygon": [[0.1, 0.1], [0.8, 0.1], [0.8, 0.8], [0.1, 0.8]],
                        "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
                        "groups_watched": [], "groups_forbidden": ["four_wheelers"], "rule_parameters": {}}]}
    overrides = [{"scope": "roi", "scope_public_id": roi_id, "config": {"behaviors": {"near_moto": {
        "enabled": enabled, "schedules": [{"days": [1], "start": "23:00", "end": "05:00"}],
    }}}}]
    frame = np.zeros((200, 200, 3), dtype=np.uint8)
    packets = iter(FramePacket(frame, n+1, n/4) for n in range(25))

    def pipeline(config, _root, *, recovery):
        manager = TrackStateManager(
            class_names=config.class_names, class_groups=config.class_groups, class_vote_window=3,
            id_recovery_window_frames=3, id_recovery_iou_threshold=0.3, id_recovery_distance_pixels=20,
            person_moto_rules=PersonMotoRules(True, 80, 0.3, 2, 2), **recovery,
        )
        # The boxes overlap, so person_moto is derived, while both actual tracks remain available to the rule.
        tracks = [SimpleNamespace(track_id=1, class_id=0, bbox=(40, 50, 64, 80), confidence=0.96),
                  SimpleNamespace(track_id=2, class_id=3, bbox=(46, 35, 64, 75), confidence=0.96)]
        return AIPipeline(SimpleNamespace(detect=lambda _: []), SimpleNamespace(update=lambda *_: tracks),
                          manager, ZoneManager([]))

    monday = datetime(2026, 11, 30, hour, tzinfo=timezone.utc)
    monkeypatch.setattr(runtime, "time", SimpleNamespace(time=monday.timestamp, monotonic=runtime.time.monotonic))
    monkeypatch.setattr(runtime, "build_pipeline", pipeline)
    monkeypatch.setattr(runtime, "MP4VideoSource", lambda _: SimpleNamespace(read=lambda: next(packets, None),
                                                                            close=lambda: None, fps=4))
    publisher = runtime.LiveFramePublisher
    ticks = count()
    monkeypatch.setattr(runtime, "LiveFramePublisher",
                        lambda *args, **kwargs: publisher(*args, clock=lambda: next(ticks)/4, **kwargs))
    for key, value in {
        "ENABLE_BEHAVIOR_TRACKING": "1", "VIDEO_ROOT": str(tmp_path), "MEDIA_ROOT": str(tmp_path / "media"),
        "REDIS_EVENT_STREAM": "test-events", "REDIS_LIVE_FRAME_PREFIX": "test-live",
    }.items():
        monkeypatch.setenv(key, value)
    events, live, observed = [], [], []
    sink = SimpleNamespace(set=lambda _, value: live.append(json.loads(value)),
                           xadd=lambda _, fields: events.append(json.loads(fields["payload"])))
    assert runtime.run_camera(sink, camera, overrides, FastReplay(), tmp_path,
                              near_moto_observer=lambda session, packet, result: observed.append((session, packet, result))) == "eof"
    assert not events  # The independent restricted ROI allows the fixture's object groups.
    assert any(row["semantic_class"] == "person_moto" for metadata in live for row in metadata["objects"])
    starts = [(session, packet, result.started[0]) for session, packet, result in observed if result.started]
    if not expected:
        assert not starts and not any(result.ended for _, _, result in observed)
        return
    assert len(starts) == 1
    session, packet, signal = starts[0]
    assert str(session) == live[0]["camera_session_id"]
    assert packet.frame_number == 21 and signal.duration_ms == 2000
    assert signal.roi_id == roi_id and signal.vehicle_track_id == 1 and signal.person_track_ids == (2,)
    assert signal.bbox == (40, 50, 64, 80)
    ended = observed[-1][2].ended[0]
    assert ended.occurrence_id == signal.occurrence_id and ended.end_reason == "source_ended"
    assert ended.duration_ms == 3000
