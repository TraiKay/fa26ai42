from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from app.config.events_config import load_events_config
from app.events.security_event_engine import (
    EventFrame,
    EventObservation,
    SecurityEventEngine,
)
from app.zones.zone_manager import Zone


REUSE_PROJECT_ROOT = Path(__file__).resolve().parents[3]
CAMERA_ID = "018f479c-d3dc-7a14-9364-f11e0fc51ea1"
ROI_ID = "018f479e-0864-7598-84c8-0377efb313f0"


def config_with_zero_debounce():
    config = load_events_config(REUSE_PROJECT_ROOT / "config" / "events.yaml")
    return replace(config, timing=replace(config.timing, debounce_seconds=0))


def zone(
    rule_type: str,
    *,
    watched: frozenset[str] = frozenset(),
    forbidden: frozenset[str] = frozenset(),
    dwell_seconds: float | None = None,
) -> Zone:
    parameters = {} if dwell_seconds is None else {"dwell_seconds": dwell_seconds}
    return Zone(
        zone_id=ROI_ID,
        name="Khu vực kiểm thử",
        rule_type=rule_type,
        polygon=((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)),
        groups_watched=watched,
        groups_forbidden=forbidden,
        rule_parameters=parameters,
    )


def observation(zone: Zone, *, group: str = "people", class_id: int = 3, class_name: str = "person") -> EventObservation:
    return EventObservation(
        zone=zone,
        canonical_track_id="track-7",
        class_id=class_id,
        class_name=class_name,
        group=group,
        confidence=0.9,
        bbox=(10.0, 10.0, 30.0, 50.0),
        foot_point=(20.0, 50.0),
        semantic_class=class_name,
    )


def frame(at: float, *observations: EventObservation) -> EventFrame:
    return EventFrame(CAMERA_ID, at, tuple(observations))


def test_intrusion_starts_only_for_watched_group() -> None:
    engine = SecurityEventEngine(config_with_zero_debounce(), event_id_factory=lambda: "018f47a2-8f43-7f2a-8c4e-6f10d27a8b21")
    intrusion = zone("intrusion", watched=frozenset({"people", "two_wheelers"}))

    ignored = engine.process_frame(
        frame(1_800_000_000.0, observation(intrusion, group="four_wheelers", class_id=4, class_name="car"))
    )
    started = engine.process_frame(frame(1_800_000_001.0, observation(intrusion)))

    assert ignored == ()
    assert [transition.payload["lifecycle"] for transition in started] == ["start"]
    assert started[0].payload["event_type"] == "intrusion"


def test_restricted_starts_only_for_forbidden_group() -> None:
    engine = SecurityEventEngine(config_with_zero_debounce(), event_id_factory=lambda: "018f47a2-8f43-7f2a-8c4e-6f10d27a8b21")
    restricted = zone("restricted", forbidden=frozenset({"four_wheelers"}))

    ignored = engine.process_frame(frame(1_800_000_000.0, observation(restricted)))
    started = engine.process_frame(
        frame(
            1_800_000_001.0,
            observation(restricted, group="four_wheelers", class_id=4, class_name="car"),
        )
    )

    assert ignored == ()
    assert started[0].payload["event_type"] == "restricted"


def test_loitering_uses_roi_dwell_and_resets_after_leaving() -> None:
    engine = SecurityEventEngine(config_with_zero_debounce(), event_id_factory=lambda: "018f47a2-8f43-7f2a-8c4e-6f10d27a8b21")
    loitering = zone("loitering", watched=frozenset({"people"}), dwell_seconds=3)
    person = observation(loitering)

    assert engine.process_frame(frame(1_800_000_000.0, person)) == ()
    assert engine.process_frame(frame(1_800_000_002.9, person)) == ()
    started = engine.process_frame(frame(1_800_000_003.0, person))
    assert started[0].payload["event_type"] == "loitering"

    another_engine = SecurityEventEngine(config_with_zero_debounce())
    assert another_engine.process_frame(frame(1_800_000_000.0, person)) == ()
    assert another_engine.process_frame(frame(1_800_000_002.0)) == ()
    assert another_engine.process_frame(frame(1_800_000_004.0, person)) == ()
