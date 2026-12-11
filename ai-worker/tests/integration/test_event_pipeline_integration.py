from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np

from app.config.events_config import load_events_config
from app.events.pipeline_adapter import event_frame_from_pipeline
from app.events.security_event_engine import SecurityEventEngine
from app.media.evidence_manager import EvidenceManager
from app.pipeline import EntityROIMatch, PipelineFrameResult
from app.tracking.track_state_manager import FrameTrackState, SemanticEntity, TrackSnapshot
from app.zones.zone_manager import Zone, ZoneManager


REUSE_PROJECT_ROOT = Path(__file__).resolve().parents[3]
CAMERA_ID = "018f479c-d3dc-7a14-9364-f11e0fc51ea1"
ROI_ID = "018f479e-0864-7598-84c8-0377efb313f0"
EVENT_ID = "018f47a2-8f43-7f2a-8c4e-6f10d27a8b21"


def test_pipeline_person_moto_becomes_one_contract_event_with_snapshot(tmp_path: Path) -> None:
    moto_track = TrackSnapshot(
        canonical_id=4,
        bbox=(10.0, 30.0, 70.0, 80.0),
        confidence=0.92,
        stable_class_id=0,
        stable_class_name="moto",
        group="two_wheelers",
        foot_point=(40.0, 80.0),
        class_votes={0: 5},
        raw_track_ids=frozenset({40}),
    )
    person_track = TrackSnapshot(
        canonical_id=3,
        bbox=(25.0, 10.0, 55.0, 60.0),
        confidence=0.90,
        stable_class_id=3,
        stable_class_name="person",
        group="people",
        foot_point=(40.0, 60.0),
        class_votes={3: 5},
        raw_track_ids=frozenset({30}),
    )
    entity = SemanticEntity(
        canonical_id=4,
        semantic_class="person_moto",
        group="two_wheelers",
        bbox=(10.0, 10.0, 70.0, 80.0),
        foot_point=(40.0, 80.0),
        confidence=0.90,
        member_canonical_ids=(3, 4),
    )
    zone = Zone(
        zone_id=ROI_ID,
        name="Cổng sau",
        rule_type="intrusion",
        polygon=((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)),
        groups_watched=frozenset({"two_wheelers"}),
    )
    zone_manager = ZoneManager([zone])
    result = PipelineFrameResult(
        frame_number=10,
        observed_at=0.4,
        detection_count=2,
        state=FrameTrackState((person_track, moto_track), (entity,)),
        roi_matches=(EntityROIMatch(entity, (ROI_ID,)),),
    )
    event_frame = event_frame_from_pipeline(
        camera_id=CAMERA_ID,
        camera_session_id="session-a",
        source_timestamp_utc=1_800_000_000.0,
        pipeline_result=result,
        zone_manager=zone_manager,
    )

    config = load_events_config(REUSE_PROJECT_ROOT / "config" / "events.yaml")
    config = replace(
        config,
        timing=replace(config.timing, debounce_seconds=0),
        media=replace(config.media, clip_enabled=False),
    )
    engine = SecurityEventEngine(config, event_id_factory=lambda: EVENT_ID)
    transitions = engine.process_frame(event_frame)

    assert len(transitions) == 1
    payload = transitions[0].payload
    assert payload["object"]["class_id"] == 0
    assert payload["object"]["class_name"] == "moto"
    assert payload["attributes"]["semantic_class"] == "person_moto"
    assert payload["canonical_track_id"] == "session-a:4"

    evidence = EvidenceManager(tmp_path, config.media, source_fps=25)
    evidence.observe_frame(CAMERA_ID, 1_800_000_000.0, np.zeros((100, 100, 3), np.uint8))
    with_media = evidence.handle_transition(transitions[0])
    snapshot_path = with_media.payload["media"]["snapshot_path"]
    assert snapshot_path is not None
    assert (tmp_path / snapshot_path).is_file()
