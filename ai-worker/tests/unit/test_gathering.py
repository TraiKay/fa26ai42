import pytest

from app.events.gathering import Gathering, GatheringSettings
from app.tracking.track_state_manager import TrackSnapshot


SIZE = (640, 480)


def person(identifier, x, y=220, name="person"):
    class_id = 3 if name == "person" else 0
    return TrackSnapshot(identifier, (x-8, y-36, x+8, y), 0.9, class_id, name, "people",
                         (x, y), {class_id: 1}, frozenset({identifier}))


def group(*items):
    return tuple(person(identifier, x) for identifier, x in items)


def monitor(*, threshold=30, enabled=True):
    return Gathering(GatheringSettings(enabled, threshold, 0.12, 0.015, 3, 1, 2))


@pytest.mark.parametrize("fps", [4, 5, 15, 30])
def test_three_stationary_people_highlight_at_threshold_and_keep_counting(fps):
    rule = monitor()
    people = group((1, 120), (2, 145), (3, 170)) + (person(4, 180, name="moto"),)
    for index in range(fps * 33):
        frame = rule.observe(index / fps, people, SIZE)
        assert not frame.visible and not frame.started
    frame = rule.observe(33, people, SIZE)
    signal = frame.started[0]
    assert frame.visible == frame.started and signal.person_track_ids == (1, 2, 3)
    assert signal.duration_ms == 30000 and signal.first_observed_at == 3
    assert signal.bbox == (112, 184, 178, 220)
    next_frame = rule.observe(33.25, people, SIZE)
    assert not next_frame.started and next_frame.visible[0].group_id == signal.group_id
    assert next_frame.visible[0].duration_ms == 30250


@pytest.mark.parametrize("scenario", ["two", "far", "chain", "walking", "rotating", "slow_drift"])
def test_disjoint_people_or_moving_groups_never_trigger(scenario):
    rule = monitor(threshold=10)
    for tick in range(160):
        at = tick / 4
        if scenario == "two":
            tracks = group((1, 120), (2, 150)) + (person(3, 180, name="moto"),)
        elif scenario == "far":
            tracks = group((1, 120), (2, 350), (3, 540))
        elif scenario == "chain":
            tracks = group((1, 120), (2, 200), (3, 280))
        elif scenario == "walking":
            tracks = group((1, 100 + 10 * at), (2, 120 + 10 * at), (3, 140 + 10 * at))
        elif scenario == "slow_drift":
            tracks = group((1, 100 + 2 * at), (2, 120 + 2 * at), (3, 140 + 2 * at))
        else:
            tracks = group((1, 100), (2, 120), (3 + int(at // 4), 140))
        assert not rule.observe(at, tracks, SIZE).visible


def test_timer_follows_initial_core_when_people_join_and_leave():
    rule = monitor(threshold=1)
    tracks = group((1, 120), (2, 145), (3, 170), (4, 195))
    for second in range(5):
        last = rule.observe(second, tracks, SIZE)
    first = last.started[0]
    subset = group((1, 120), (2, 145), (3, 170), (5, 195))
    remaining = rule.observe(5, subset, SIZE).visible[0]
    assert remaining.group_id == first.group_id and remaining.person_track_ids == (1, 2, 3)
    for second in (6, 7, 8):
        joined = rule.observe(second, subset, SIZE).visible[0]
    assert joined.group_id == first.group_id and joined.person_track_ids == (1, 2, 3, 5)
    replacement = group((1, 120), (2, 145), (5, 195))
    assert not rule.observe(9, replacement, SIZE).visible
    new = rule.observe(10, replacement, SIZE).started[0]
    assert new.group_id != first.group_id and new.occurrence_id != first.occurrence_id and new.duration_ms == 1000
    result = rule.observe(11, replacement, SIZE)
    assert result.ended[0].group_id == first.group_id
    assert result.ended[0].end_reason == "group_dispersed"


def test_two_groups_stay_separate_and_brief_loss_pauses_the_timer():
    rule = monitor(threshold=1)
    tracks = group((1, 100), (2, 125), (3, 150), (4, 350), (5, 375), (6, 400))
    for second in range(5):
        active = rule.observe(second, tracks, SIZE)
    left, right = active.started
    partial = rule.observe(4.25, tracks[1:], SIZE)
    assert [item.group_id for item in partial.visible] == [right.group_id]
    restored = rule.observe(4.5, tracks, SIZE)
    signals = {item.group_id: item for item in restored.visible}
    assert len(signals) == 2 and len({person for item in signals.values() for person in item.person_track_ids}) == 6
    assert signals[left.group_id].duration_ms == left.duration_ms
    assert signals[right.group_id].duration_ms == right.duration_ms + 500
    assert {item.group_id for item in rule.expire(7).ended} == {left.group_id, right.group_id}
    assert not rule.finish().ended


def test_disabled_rule_and_shutdown_do_not_keep_group_state():
    tracks = group((1, 120), (2, 145), (3, 170))
    off = monitor(threshold=1, enabled=False)
    on = monitor(threshold=1)
    for second in range(5):
        assert not off.observe(second, tracks, SIZE).visible
        result = on.observe(second, tracks, SIZE)
    assert result.started
    assert on.finish("camera_stopped").ended[0].end_reason == "camera_stopped"
    assert not on.observe(0, tracks, SIZE).visible


def test_five_seconds_of_walking_do_not_count_toward_stationary_duration():
    rule = monitor(threshold=1)
    for second in range(10):
        offset = min(second, 5) * 20
        result = rule.observe(second, group((1, 120+offset), (2, 145+offset), (3, 170+offset)), SIZE)
        if second < 9:
            assert not result.visible
    assert result.started[0].duration_ms == 1000


def test_neighboring_pair_does_not_steal_a_member_from_a_valid_trio():
    rule = monitor(threshold=1)
    people = group((1, 100), (2, 160), (3, 205), (4, 240))
    for second in range(5):
        result = rule.observe(second, people, SIZE)
    assert [item.person_track_ids for item in result.started] == [(2, 3, 4)]
