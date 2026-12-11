from pathlib import Path

from app.config.events_config import load_events_config
from app.events.security_event_engine import EventFrame, EventObservation, SecurityEventEngine
from app.zones.zone_manager import Zone


REUSE_PROJECT_ROOT = Path(__file__).resolve().parents[3]
CAMERA_ID = "018f479c-d3dc-7a14-9364-f11e0fc51ea1"
ROI_ID = "018f479e-0864-7598-84c8-0377efb313f0"
ZONE = Zone(
    zone_id=ROI_ID,
    name="Cổng sau",
    rule_type="intrusion",
    polygon=((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)),
    groups_watched=frozenset({"people"}),
)
OBSERVATION = EventObservation(
    zone=ZONE,
    canonical_track_id="track-7",
    class_id=3,
    class_name="person",
    group="people",
    confidence=0.9,
    bbox=(10.0, 10.0, 30.0, 50.0),
    foot_point=(20.0, 50.0),
    semantic_class="person",
)


def event_frame(at: float, present: bool = True) -> EventFrame:
    return EventFrame(CAMERA_ID, at, (OBSERVATION,) if present else ())


def create_engine() -> SecurityEventEngine:
    config = load_events_config(REUSE_PROJECT_ROOT / "ai-worker/tests/fixtures/events-v1.json")
    event_ids = iter(
        [
            "018f47a2-8f43-7f2a-8c4e-6f10d27a8b21",
            "018f47a2-8f43-7f2a-8c4e-6f10d27a8b22",
        ]
    )
    return SecurityEventEngine(config, event_id_factory=lambda: next(event_ids))


def test_debounce_start_update_and_dedup_keep_one_event_id() -> None:
    engine = create_engine()
    assert engine.process_frame(event_frame(1_800_000_000.0)) == ()
    assert engine.process_frame(event_frame(1_800_000_000.9)) == ()

    started = engine.process_frame(event_frame(1_800_000_001.0))
    event_id = started[0].payload["event_id"]
    assert [item.payload["lifecycle"] for item in started] == ["start"]

    assert engine.process_frame(event_frame(1_800_000_005.9)) == ()
    updated = engine.process_frame(event_frame(1_800_000_006.0))
    assert [item.payload["lifecycle"] for item in updated] == ["update"]
    assert updated[0].payload["event_id"] == event_id
    assert updated[0].payload["dedup_key"] == started[0].payload["dedup_key"]


def test_grace_reappearance_continues_event_then_end_starts_cooldown() -> None:
    engine = create_engine()
    engine.process_frame(event_frame(1_800_000_000.0))
    started = engine.process_frame(event_frame(1_800_000_001.0))
    event_id = started[0].payload["event_id"]

    assert engine.process_frame(event_frame(1_800_000_002.0, present=False)) == ()
    assert engine.process_frame(event_frame(1_800_000_002.5)) == ()
    assert engine.process_frame(event_frame(1_800_000_003.5, present=False)) == ()
    ended = engine.process_frame(event_frame(1_800_000_004.5, present=False))

    assert [item.payload["lifecycle"] for item in ended] == ["end"]
    assert ended[0].payload["event_id"] == event_id
    assert ended[0].payload["timestamps"]["ended_at"].endswith("Z")
    assert ended[0].payload["attributes"]["end_reason"] == "condition_absent_after_grace"

    assert engine.process_frame(event_frame(1_800_000_005.0)) == ()
    assert engine.process_frame(event_frame(1_800_000_034.4)) == ()
    assert engine.process_frame(event_frame(1_800_000_034.5)) == ()
    restarted = engine.process_frame(event_frame(1_800_000_035.5))
    assert restarted[0].payload["lifecycle"] == "start"
    assert restarted[0].payload["event_id"] != event_id


def test_source_timestamp_cannot_move_backwards() -> None:
    engine = create_engine()
    engine.process_frame(event_frame(100.0))

    try:
        engine.process_frame(event_frame(99.0))
    except ValueError as error:
        assert "backwards" in str(error)
    else:
        raise AssertionError("backwards source timestamp was accepted")
