from datetime import datetime, timedelta, timezone

import pytest

from app.events.person_near_moto import NearMotoSettings, PersonNearMoto, ScheduleWindow
from app.tracking.track_state_manager import TrackSnapshot
from app.zones.zone_manager import Zone


MONDAY_OPEN = datetime(2026, 11, 30, 16, tzinfo=timezone.utc)
SIZE = (640, 480)
ZONE = Zone("parking", "Bãi xe", "intrusion", ((80, 80), (500, 80), (500, 400), (80, 400)))


def track(code, name, x, y=225):
    return TrackSnapshot(code, (x-8, y-30, x+8, y), .9, 3 if name == "person" else 0, name,
                         "people" if name == "person" else "two_wheelers", (x, y), {}, frozenset({code}))


def rule():
    return PersonNearMoto(ZONE.zone_id, NearMotoSettings(True, (ScheduleWindow((1,), 23*60, 5*60),),
                          .04, 2, 3, .015, 1, 2))


def observe(engine, at, tracks, *, wall=None, zone=ZONE):
    return engine.observe(at, wall if wall is not None else MONDAY_OPEN + timedelta(seconds=at), tuple(tracks), zone, SIZE)


@pytest.mark.parametrize(("hours", "open_now"), [(-.01, False), (0, True), (2, True), (6, False), (24, False)])
def test_schedule_uses_start_day_and_excludes_end(hours, open_now):
    window = ScheduleWindow((1,), 23*60, 5*60)
    assert window.contains(MONDAY_OPEN + timedelta(hours=hours)) is open_now


@pytest.mark.parametrize("fps", [4, 15, 30])
def test_stationary_bike_highlight_requires_three_seconds_then_two_seconds_near(fps):
    engine = rule()
    bike, person = track(12, "moto", 210), track(8, "person", 231)
    for index in range(fps*5):
        assert not observe(engine, index / fps, [bike, person]).visible
    result = observe(engine, 5, [bike, person])
    signal = result.started[0]
    assert result.visible == result.started
    assert signal.vehicle_track_id == 12 and signal.person_track_ids == (8,)
    assert signal.roi_id == "parking" and signal.bbox == bike.bbox and signal.duration_ms == 2000
    updated = observe(engine, 5.5, [bike, person])
    assert updated.visible[0].occurrence_id == signal.occurrence_id and updated.visible[0].duration_ms == 2500
    assert observe(engine, 6, [bike, track(8, "person", 320)]).ended[0].end_reason == "person_left"


def test_moving_outside_or_ambiguous_bikes_and_walkby_do_not_trigger():
    bike, person = track(12, "moto", 210), track(8, "person", 225)
    cases = (
        lambda tick: [track(12, "moto", 210+5*tick), track(8, "person", 220+5*tick)],
        lambda _: [track(12, "moto", 64), track(8, "person", 65)],
        lambda _: [bike, track(13, "moto", 235), person],
        lambda tick: [bike, track(8, "person", 144+7*tick)],
    )
    for tracks_at in cases:
        engine = rule()
        for tick in range(25):
            assert not observe(engine, tick / 4, tracks_at(tick)).visible


def test_shared_vehicle_occurrence_survives_one_person_leaving_and_stops_at_schedule_end():
    engine = rule()
    bike, first, second = track(12, "moto", 210), track(8, "person", 225), track(9, "person", 201)
    close = MONDAY_OPEN + timedelta(hours=6)
    for second_at in range(6):
        result = observe(engine, second_at, [bike, first, second], wall=close+timedelta(seconds=second_at-7))
    signal = result.started[0]
    assert signal.person_track_ids == (8, 9)
    left = observe(engine, 6, [bike, track(8, "person", 340), second], wall=close-timedelta(seconds=1))
    assert left.visible[0].person_track_ids == (9,)
    assert left.visible[0].occurrence_id == signal.occurrence_id
    assert observe(engine, 7, [bike, second], wall=close).ended[0].end_reason == "schedule_closed"
    assert not observe(engine, 8, [bike, second], wall=close+timedelta(seconds=1)).ended


def test_grace_hides_stale_signal_and_excludes_gap_from_timer_then_expires():
    engine = rule()
    bike, person = track(12, "moto", 210), track(8, "person", 225)
    for second in range(6):
        result = observe(engine, second, [bike, person])
    signal = result.started[0]
    assert not observe(engine, 5.25, [bike]).visible
    returned = observe(engine, 5.5, [bike, person]).visible[0]
    assert returned.occurrence_id == signal.occurrence_id and returned.duration_ms == signal.duration_ms
    ended = engine.expire(8, MONDAY_OPEN+timedelta(seconds=8)).ended[0]
    assert ended.end_reason == "observation_lost" and ended.last_observed_at == 5.5
    assert not engine.finish().ended


@pytest.mark.parametrize("new_x, reason", [(224, "vehicle_moved"), (505, "vehicle_left_roi")])
def test_vehicle_movement_or_roi_exit_ends_the_current_signal(new_x, reason):
    engine = rule()
    bike, person = track(12, "moto", 210), track(8, "person", 225)
    for second in range(6):
        result = observe(engine, second, [bike, person])
    assert result.started
    ended = observe(engine, 6, [track(12, "moto", new_x), person])
    assert not ended.visible and ended.ended[0].end_reason == reason


def test_daytime_and_sunday_into_monday_use_local_weekday():
    assert ScheduleWindow((1,), 22*60, 23*60).contains(MONDAY_OPEN-timedelta(minutes=30))
    assert not ScheduleWindow((1,), 22*60, 23*60).contains(MONDAY_OPEN)
    assert ScheduleWindow((7,), 23*60, 5*60).contains(MONDAY_OPEN-timedelta(hours=20))


def test_always_on_runs_without_schedules_and_supports_5s_confirm_with_schedule_toggle():
    engine = PersonNearMoto(
        ZONE.zone_id,
        NearMotoSettings(True, (), 0.04, 5, 3, 0.015, 1, 2, always_on=True),
    )
    bike, person = track(12, "moto", 210), track(8, "person", 231)
    # 3s parked -> contact starts at t=3s; confirm_seconds=5s -> silent through t=7.5s, starts at t=8.0s
    for tick in range(16):
        res = observe(engine, tick * 0.5, [bike, person])
        assert not res.visible
        assert not res.started
    started_res = observe(engine, 8.0, [bike, person])
    assert len(started_res.started) == 1
    assert started_res.started[0].duration_ms == 5000

    # Disabling always_on mid-stream when current wall time is outside schedules closes immediately
    closed_schedule = (ScheduleWindow((4,), 10 * 60, 11 * 60),)
    engine.settings = NearMotoSettings(True, closed_schedule, 0.04, 5, 3, 0.015, 1, 2, always_on=False)
    ended_res = observe(engine, 8.5, [bike, person])
    assert len(ended_res.ended) == 1
    assert ended_res.ended[0].end_reason == "schedule_closed"


def test_transient_person_flicker_within_gap_preserves_progress_without_counting_gap():
    engine = PersonNearMoto(
        ZONE.zone_id,
        NearMotoSettings(True, (), 0.1, 2.0, 3.0, 0.015, 1.0, 2.0, always_on=True),
    )
    bike, person = track(12, "moto", 210), track(8, "person", 250)
    # Park 3s then accumulate 1.0s contact (3.0 -> 4.0)
    for half_sec in range(9):
        assert not observe(engine, half_sec * 0.5, [bike, person]).started
    # Brief 0.5s detection flicker (<= 1.0s max_observation_gap_seconds) pauses timer without wiping 1.0s progress.
    assert not observe(engine, 4.5, [bike]).started
    resumed = observe(engine, 5.0, [bike, person])
    assert not resumed.started  # unobserved gap 0.5s excluded -> accumulated still 1.0s (< 2.0s)
    assert not observe(engine, 5.5, [bike, person]).started  # accumulated = 1.5s
    started_res = observe(engine, 6.0, [bike, person])  # accumulated = 2.0s -> triggers!
    assert len(started_res.started) == 1
    assert started_res.started[0].duration_ms == 2000

    # A gap > max_observation_gap_seconds (1.0s) resets unconfirmed contact duration cleanly.
    engine2 = PersonNearMoto(
        ZONE.zone_id,
        NearMotoSettings(True, (), 0.1, 2.0, 3.0, 0.015, 1.0, 2.0, always_on=True),
    )
    for half_sec in range(9):
        observe(engine2, half_sec * 0.5, [bike, person])
    observe(engine2, 4.5, [bike])
    observe(engine2, 5.0, [bike])
    observe(engine2, 5.5, [bike, person])  # 1.5s gap > 1.0s -> reset to 0
    assert not observe(engine2, 6.5, [bike, person]).started  # only 1.0s after reset
    assert len(observe(engine2, 7.5, [bike, person]).started) == 1
