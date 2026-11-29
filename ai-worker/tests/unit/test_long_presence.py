import pytest

from app.events.long_presence import LongPresence, PresenceSettings
from app.tracking.track_state_manager import TrackSnapshot


def track(track_id=8, class_name="person"):
    return TrackSnapshot(track_id, (10, 10, 30, 50), 0.9, 3, class_name,
                         "people", (20, 50), {3: 1}, frozenset({track_id}))


def monitor(*, enabled=True, threshold=60):
    return LongPresence(PresenceSettings(enabled, ("person",), threshold, 1, 2))


@pytest.mark.parametrize("fps", [4, 5, 15, 30])
def test_yellow_presence_starts_at_one_minute_and_keeps_counting(fps):
    rule = monitor()
    for i in range(60 * fps):
        frame = rule.observe(i / fps, (track(), track(9, "moto")))
        assert not frame.visible and not frame.started
    triggered = rule.observe(60, (track(), track(9, "moto")))
    assert triggered.visible == triggered.started
    first = triggered.started[0]
    assert first.track_id == 8 and first.duration_ms == 60000
    assert first.first_observed_at == 0 and first.started_at == 60
    later = rule.observe(60 + 1 / fps, (track(),))
    assert not later.started and later.visible[0].occurrence_id == first.occurrence_id
    assert later.visible[0].duration_ms > first.duration_ms


def test_missing_observation_pauses_then_expires_without_counting_the_gap():
    rule = monitor(threshold=1)
    rule.observe(0, (track(),))
    first = rule.observe(1, (track(),)).started[0]
    missing = rule.observe(1.25, ())
    assert not missing.visible and not missing.ended
    resumed = rule.observe(2.25, (track(),)).visible[0]
    assert resumed.occurrence_id == first.occurrence_id and resumed.duration_ms == 1000
    after_gap = rule.observe(3.5, (track(),)).visible[0]
    assert after_gap.duration_ms == 1000
    ended = rule.expire(6)
    assert len(ended) == 1 and ended[0].last_observed_at == 3.5
    assert not rule.expire(7)
    assert not rule.observe(8, (track(),)).visible


def test_shutdown_ends_once_and_new_observer_has_no_old_time():
    rule = monitor(threshold=1)
    rule.observe(0, (track(),))
    first = rule.observe(1, (track(),)).started[0]
    assert rule.finish() == (first,)
    assert not rule.finish()
    fresh = monitor(threshold=1)
    assert not fresh.observe(100, (track(),)).visible


def test_disabled_rule_and_new_track_cannot_inherit_dwell():
    disabled = monitor(enabled=False, threshold=1)
    assert not disabled.observe(0, (track(),)).visible
    assert not disabled.observe(1, (track(),)).visible
    rule = monitor(threshold=1)
    rule.observe(0, (track(),))
    assert not rule.observe(1, (track(9),)).visible
    assert rule.observe(2, (track(9),)).visible[0].track_id == 9


def test_duplicate_and_backward_timestamps():
    rule = monitor(threshold=1)
    rule.observe(1, (track(),))
    assert not rule.observe(1, (track(),)).visible
    with pytest.raises(ValueError, match="timestamp"):
        rule.observe(0, (track(),))
