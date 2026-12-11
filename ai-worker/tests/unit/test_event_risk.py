from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from app.config.events_config import load_events_config
from app.events.security_event_engine import EventFrame, EventObservation, SecurityEventEngine
from app.zones.zone_manager import Zone


REUSE_PROJECT_ROOT = Path(__file__).resolve().parents[3]
CAMERA_ID = "018f479c-d3dc-7a14-9364-f11e0fc51ea1"
ROI_ID = "018f479e-0864-7598-84c8-0377efb313f0"
EVENT_ID = "018f47a2-8f43-7f2a-8c4e-6f10d27a8b21"


def observation() -> EventObservation:
    zone = Zone(
        zone_id=ROI_ID,
        name="Cổng sau",
        rule_type="intrusion",
        polygon=((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)),
        groups_watched=frozenset({"people"}),
    )
    return EventObservation(
        zone=zone,
        canonical_track_id="track-7",
        class_id=3,
        class_name="person",
        group="people",
        confidence=0.9,
        bbox=(10.0, 10.0, 30.0, 50.0),
        foot_point=(20.0, 50.0),
        semantic_class="person",
    )


def test_duration_bonus_updates_risk_from_high_to_critical() -> None:
    config = load_events_config(REUSE_PROJECT_ROOT / "ai-worker/tests/fixtures/events-v1.json")
    config = replace(config, timing=replace(config.timing, debounce_seconds=0))
    engine = SecurityEventEngine(config, event_id_factory=lambda: EVENT_ID)
    item = observation()

    started = engine.process_frame(EventFrame(CAMERA_ID, 1_800_000_000.0, (item,)))
    updated = engine.process_frame(EventFrame(CAMERA_ID, 1_800_000_060.0, (item,)))

    assert started[0].payload["risk"] == {
        "score": 70,
        "level": "HIGH",
        "factors": {"base": 70, "duration_bonus": 0},
    }
    assert updated[0].payload["risk"] == {
        "score": 80,
        "level": "CRITICAL",
        "factors": {"base": 70, "duration_bonus": 10},
    }


def test_risk_score_is_capped_at_100() -> None:
    config = load_events_config(REUSE_PROJECT_ROOT / "ai-worker/tests/fixtures/events-v1.json")
    high_bases = dict(config.risk.base_scores)
    high_bases["intrusion"] = 99
    config = replace(
        config,
        timing=replace(config.timing, debounce_seconds=0),
        risk=replace(config.risk, base_scores=high_bases),
    )
    engine = SecurityEventEngine(config, event_id_factory=lambda: EVENT_ID)
    item = observation()
    engine.process_frame(EventFrame(CAMERA_ID, 1_800_000_000.0, (item,)))

    updated = engine.process_frame(EventFrame(CAMERA_ID, 1_800_000_060.0, (item,)))

    assert updated[0].payload["risk"]["score"] == 100
    assert updated[0].payload["risk"]["level"] == "CRITICAL"
