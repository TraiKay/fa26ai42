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


@pytest.mark.parametrize("whole_frame, roi_enabled, threshold", [
    (True, True, 60), (False, True, 60), (True, False, 62),
])
def test_runtime_combines_presence_and_roi_with_independent_controls(tmp_path, monkeypatch,
                                                                 whole_frame, roi_enabled, threshold):
    project = Path(__file__).resolve().parents[3]
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    for name in ("ai.yaml", "events.yaml", "behaviors.yaml"):
        (config_dir / name).write_bytes((project / "config" / name).read_bytes())
    camera_id, roi_id = str(uuid4()), str(uuid4())
    camera = {"public_id": camera_id, "source_type": "file", "source_uri": "fixture.mp4", "secret_ref": None,
              "rois": [{"public_id": roi_id, "name": "Vùng theo dõi", "rule_type": "loitering", "enabled": True,
                        "polygon": [[0.4, 0], [1, 0], [1, 1], [0.4, 1]],
                        "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
                        "groups_watched": ["people"], "groups_forbidden": [], "rule_parameters": {"dwell_seconds": 1}}]}
    overrides = [{"scope": "camera", "scope_public_id": camera_id, "config": {"behaviors": {
        "presence": {"enabled": whole_frame, "threshold_seconds": threshold},
        "roi_loitering": {"enabled": roi_enabled},
    }}}]
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    sequence = 0

    def read():
        nonlocal sequence
        sequence += 1
        if sequence <= 257:
            return FramePacket(frame, sequence, (sequence - 1) / 4)
        return None

    def pipeline(config, _root, *, recovery):
        manager = TrackStateManager(
            class_names=config.class_names, class_groups=config.class_groups,
            class_vote_window=3, id_recovery_window_frames=3, id_recovery_iou_threshold=0.3,
            id_recovery_distance_pixels=20, person_moto_rules=PersonMotoRules(False, 80, 0.3, 2, 2),
            **recovery,
        )

        def tracks(*_):
            x = 44 if sequence >= 241 else 12
            return [SimpleNamespace(track_id=1, class_id=3, bbox=(x, 10, x+16, 60), confidence=0.96),
                    SimpleNamespace(track_id=2, class_id=0, bbox=(4, 63, 22, 80), confidence=0.96)]

        return AIPipeline(SimpleNamespace(detect=lambda _: []), SimpleNamespace(update=tracks), manager, ZoneManager([]))

    monkeypatch.setattr(runtime, "build_pipeline", pipeline)
    monkeypatch.setattr(runtime, "MP4VideoSource", lambda _: SimpleNamespace(read=read, close=lambda: None, fps=4))
    monkeypatch.setattr(runtime, "EvidenceManager", lambda *_args, **_kw: SimpleNamespace(
        observe_frame=lambda *_: None, handle_transition=lambda transition: transition, flush=lambda: None,
    ))
    for key, value in {
        "ENABLE_BEHAVIOR_TRACKING": "1", "VIDEO_ROOT": str(tmp_path), "MEDIA_ROOT": str(tmp_path / "media"),
        "REDIS_EVENT_STREAM": "test-events", "REDIS_LIVE_FRAME_PREFIX": "test-live",
    }.items():
        monkeypatch.setenv(key, value)
    events, live, observed = [], [], []
    sink = SimpleNamespace(set=lambda _, value: live.append(json.loads(value)),
                           xadd=lambda _, fields: events.append(json.loads(fields["payload"])))
    assert runtime.run_camera(sink, camera, overrides, FastReplay(), tmp_path,
                              presence_observer=lambda session, packet, result: observed.append((session, packet, result))) == "eof"
    assert [(event["event_type"], event["lifecycle"]) for event in events] == (
        [("loitering", "start"), ("loitering", "end")] if roi_enabled else []
    )
    assert live and all(item["schema_version"] == "1.0.0" and "behaviors" not in item for item in live)
    if not whole_frame:
        assert not observed
        return
    starts = [(session, packet, result.started[0]) for session, packet, result in observed if result.started]
    assert len(starts) == 1
    session, packet, started = starts[0]
    assert str(session) == live[0]["camera_session_id"]
    assert packet.frame_number == threshold * 4 + 1
    assert started.track_id == 1 and started.duration_ms == threshold * 1000
    assert started.bbox == (44, 10, 60, 60)
    assert all(len(result.visible) <= 1 for _, _, result in observed)
    assert observed[-1][1] is None and observed[-1][2].ended[0].duration_ms == 64000
    assert observed[-1][2].ended[0].occurrence_id == started.occurrence_id
