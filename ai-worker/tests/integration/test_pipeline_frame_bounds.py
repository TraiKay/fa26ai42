from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from app.config.events_config import load_events_config
from app.events.pipeline_adapter import event_frame_from_pipeline
from app.events.security_event_engine import SecurityEventEngine
from app.pipeline import AIPipeline
from app.tracking.track_state_manager import PersonMotoRules, TrackStateManager
from app.zones.zone_manager import Zone, ZoneManager


@pytest.mark.parametrize("bbox,expected", [
    ((-20, -10, 70, 75), (0, 0, 70, 75)),
    ((10, 10, 140, 50), (10, 10, 120, 50)),
    ((-20, 10, -1, 50), None),
])
def test_tracker_predictions_are_clipped_before_roi_and_events(bbox, expected):
    state = TrackStateManager(
        class_names={3: "person"}, class_groups={3: "people"},
        class_vote_window=3, id_recovery_window_frames=3,
        id_recovery_iou_threshold=0.3, id_recovery_distance_pixels=20,
        person_moto_rules=PersonMotoRules(False, 80, 0.3, 2, 2),
    )
    tracker = SimpleNamespace(update=lambda *_: [SimpleNamespace(
        track_id=1, bbox=bbox, confidence=0.9, class_id=3,
    )])
    zone = Zone(zone_id="roi", name="Vùng", rule_type="intrusion",
                polygon=((0, 0), (120, 0), (120, 80), (0, 80)),
                groups_watched=frozenset({"people"}))
    zones = ZoneManager([zone])
    pipeline = AIPipeline(SimpleNamespace(detect=lambda _: []), tracker, state, zones)
    result = pipeline.process_frame(np.zeros((80, 120, 3), np.uint8), frame_number=1, observed_at=1)
    if expected is None:
        assert not result.state.tracks and not result.roi_matches
        return
    assert result.state.tracks[0].bbox == expected
    assert result.state.tracks[0].foot_point == ((expected[0] + expected[2]) / 2, expected[3])
    config = load_events_config(Path(__file__).resolve().parents[3] / "config/events.yaml")
    config = replace(config, timing=replace(config.timing, debounce_seconds=0))
    frame = event_frame_from_pipeline(camera_id="camera", camera_session_id="session",
        source_timestamp_utc=1, pipeline_result=result, zone_manager=zones)
    transition, = SecurityEventEngine(config).process_frame(frame)
    assert transition.payload["object"]["bbox"] == dict(zip(("x1", "y1", "x2", "y2"), expected))
