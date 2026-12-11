import pytest

from app.tracking.track_state_manager import (
    PersonMotoRules,
    RawTrackObservation,
    TrackStateManager,
)


CLASS_NAMES = {0: "moto", 1: "truck", 2: "bus", 3: "person", 4: "car"}
CLASS_GROUPS = {0: "two_wheelers", 1: "four_wheelers", 2: "four_wheelers", 3: "people", 4: "four_wheelers"}


def observation(
    raw_track_id: int,
    class_id: int,
    bbox: tuple[float, float, float, float],
) -> RawTrackObservation:
    return RawTrackObservation(raw_track_id, bbox, 0.9, class_id)


def create_manager(*, association_enabled: bool = False, **recovery) -> TrackStateManager:
    return TrackStateManager(
        class_names=CLASS_NAMES,
        class_groups=CLASS_GROUPS,
        class_vote_window=3,
        id_recovery_window_frames=3,
        id_recovery_iou_threshold=0.30,
        id_recovery_distance_pixels=20,
        person_moto_rules=PersonMotoRules(
            enabled=association_enabled,
            max_distance_pixels=80,
            minimum_overlap_ratio=0.30,
            confirmation_frames=2,
            release_frames=2,
        ),
        **recovery,
    )


def test_class_vote_stays_stable_during_one_frame_misclassification() -> None:
    manager = create_manager()
    bbox = (0.0, 0.0, 20.0, 20.0)

    manager.observe_frame([observation(10, 0, bbox)], frame_number=1, observed_at=1.0)
    second = manager.observe_frame(
        [observation(10, 4, bbox)],
        frame_number=2,
        observed_at=2.0,
    )
    third = manager.observe_frame(
        [observation(10, 0, bbox)],
        frame_number=3,
        observed_at=3.0,
    )

    assert second.tracks[0].stable_class_name == "moto"
    assert third.tracks[0].stable_class_name == "moto"
    assert third.tracks[0].class_votes == {0: 2, 4: 1}


def test_new_raw_id_recovers_recent_inactive_canonical_id() -> None:
    manager = create_manager()
    first = manager.observe_frame(
        [observation(10, 0, (0.0, 0.0, 20.0, 20.0))],
        frame_number=1,
        observed_at=1.0,
    )
    manager.observe_frame([], frame_number=2, observed_at=2.0)
    recovered = manager.observe_frame(
        [observation(99, 0, (2.0, 0.0, 22.0, 20.0))],
        frame_number=3,
        observed_at=3.0,
    )

    assert recovered.tracks[0].canonical_id == first.tracks[0].canonical_id
    assert recovered.tracks[0].raw_track_ids == frozenset({10, 99})


def test_new_raw_id_does_not_recover_expired_track() -> None:
    manager = create_manager()
    first = manager.observe_frame(
        [observation(10, 0, (0.0, 0.0, 20.0, 20.0))],
        frame_number=1,
        observed_at=1.0,
    )
    manager.observe_frame([], frame_number=5, observed_at=5.0)
    later = manager.observe_frame(
        [observation(99, 0, (2.0, 0.0, 22.0, 20.0))],
        frame_number=6,
        observed_at=6.0,
    )

    assert later.tracks[0].canonical_id != first.tracks[0].canonical_id


def test_person_and_moto_become_one_derived_entity_after_confirmation() -> None:
    manager = create_manager(association_enabled=True)
    person = observation(30, 3, (5.0, 0.0, 15.0, 20.0))
    moto = observation(40, 0, (0.0, 10.0, 20.0, 30.0))

    first = manager.observe_frame([person, moto], frame_number=1, observed_at=1.0)
    confirmed = manager.observe_frame([person, moto], frame_number=2, observed_at=2.0)

    assert {entity.semantic_class for entity in first.entities} == {"person", "moto"}
    assert [track.stable_class_name for track in confirmed.tracks] == ["person", "moto"]
    assert len(confirmed.entities) == 1
    entity = confirmed.entities[0]
    assert entity.semantic_class == "person_moto"
    assert entity.group == "two_wheelers"
    assert len(entity.member_canonical_ids) == 2
    moto_track = next(track for track in confirmed.tracks if track.stable_class_name == "moto")
    assert entity.canonical_id == moto_track.canonical_id


def test_person_moto_association_releases_after_configured_missing_frames() -> None:
    manager = create_manager(association_enabled=True)
    person = observation(30, 3, (5.0, 0.0, 15.0, 20.0))
    moto = observation(40, 0, (0.0, 10.0, 20.0, 30.0))
    manager.observe_frame([person, moto], frame_number=1, observed_at=1.0)
    manager.observe_frame([person, moto], frame_number=2, observed_at=2.0)

    grace = manager.observe_frame([moto], frame_number=3, observed_at=3.0)
    released = manager.observe_frame([moto], frame_number=4, observed_at=4.0)

    assert [entity.semantic_class for entity in grace.entities] == ["person_moto"]
    assert [entity.semantic_class for entity in released.entities] == ["moto"]


def test_nearby_person_without_overlap_is_not_merged_with_moto() -> None:
    manager = create_manager(association_enabled=True)
    person = observation(30, 3, (21.0, 0.0, 31.0, 20.0))
    moto = observation(40, 0, (0.0, 10.0, 20.0, 30.0))

    state = None
    for frame_number in range(1, 4):
        state = manager.observe_frame(
            [person, moto],
            frame_number=frame_number,
            observed_at=float(frame_number),
        )

    assert state is not None
    assert {entity.semantic_class for entity in state.entities} == {"person", "moto"}


@pytest.mark.parametrize("fps", [4, 5, 15, 30])
@pytest.mark.parametrize("seconds, gap, recovers", [(1.0, 1.25, False), (1.5, 1.25, True), (2.0, 2.0, True), (2.0, 2.25, False)])
def test_id_recovery_uses_elapsed_time_at_each_fps(fps, seconds, gap, recovers):
    manager = create_manager(recovery_seconds=seconds, recovery_distance_ratio=0.04)
    bbox = (100, 100, 140, 190)
    first = manager.observe_frame([observation(10, 3, bbox)], frame_number=1, observed_at=2.0, frame_size=(640, 360))
    # A gap can contain processed empty frames, dropped frames, or both.
    manager.observe_frame([], frame_number=2, observed_at=2.0 + 1 / fps, frame_size=(640, 360))
    actual_gap = round(gap * fps) / fps
    later = manager.observe_frame([observation(99, 3, bbox)], frame_number=1 + round(gap * fps),
                                 observed_at=2.0 + actual_gap, frame_size=(640, 360))
    assert (later.tracks[0].canonical_id == first.tracks[0].canonical_id) is recovers


@pytest.mark.parametrize("size", [(640, 360), (1920, 1080)])
@pytest.mark.parametrize("move_ratio, recovers", [(0.04, True), (0.06, False)])
def test_distance_rule_scales_with_frame_dimension(size, move_ratio, recovers):
    manager = create_manager(recovery_seconds=1.5, recovery_distance_ratio=0.04)
    width, height = size
    x, y = width * 0.2, height * 0.2
    box_width = width * 0.025
    shift = width * move_ratio
    first = manager.observe_frame([observation(10, 3, (x, y, x + box_width, y + height * 0.2))],
                                 frame_number=1, observed_at=2.0, frame_size=size)
    later = manager.observe_frame([observation(99, 3, (x + shift, y, x + shift + box_width, y + height * 0.2))],
                                 frame_number=91, observed_at=3.0, frame_size=size)
    assert (later.tracks[0].canonical_id == first.tracks[0].canonical_id) is recovers


@pytest.mark.parametrize("before_count, after_count", [(2, 1), (1, 2)])
def test_ambiguous_recovery_leaves_old_ids_unassigned(before_count, after_count):
    manager = create_manager(recovery_seconds=1.5, recovery_distance_ratio=0.04)
    first = manager.observe_frame([observation(n, 3, (100 + n, 100, 140 + n, 190)) for n in range(before_count)],
                                  frame_number=1, observed_at=2.0, frame_size=(640, 360))
    later = manager.observe_frame([observation(90+n, 3, (100 + n, 100, 140 + n, 190)) for n in range(after_count)],
                                  frame_number=6, observed_at=3.0, frame_size=(640, 360))
    assert not {track.canonical_id for track in first.tracks} & {track.canonical_id for track in later.tracks}
    assert len({track.canonical_id for track in later.tracks}) == after_count


def test_after_source_outage_reused_raw_id_gets_a_new_canonical_id():
    manager = create_manager(recovery_seconds=1.5, recovery_distance_ratio=0.04)
    person = observation(10, 3, (100, 100, 140, 190))
    first = manager.observe_frame([person], frame_number=1, observed_at=2.0, frame_size=(640, 360))
    later = manager.observe_frame([person], frame_number=2, observed_at=4.0, frame_size=(640, 360))
    assert later.tracks[0].canonical_id != first.tracks[0].canonical_id
    manager.reset()
    new_session = manager.observe_frame([person], frame_number=1, observed_at=0.0, frame_size=(640, 360))
    assert new_session.tracks[0].canonical_id == 1


def test_cannot_take_an_active_id_even_if_the_new_observation_arrives_first():
    manager = create_manager(recovery_seconds=1.5, recovery_distance_ratio=0.04)
    person = observation(10, 3, (100, 100, 140, 190))
    first = manager.observe_frame([person], frame_number=1, observed_at=2.0, frame_size=(640, 360))
    later = manager.observe_frame([observation(99, 3, person.bbox), person], frame_number=2,
                                 observed_at=2.25, frame_size=(640, 360))
    assert later.tracks[1].canonical_id == first.tracks[0].canonical_id
    assert later.tracks[0].canonical_id != later.tracks[1].canonical_id


def test_same_raw_id_keeps_identity_after_a_short_unobserved_gap():
    manager = create_manager(recovery_seconds=1.5, recovery_distance_ratio=0.04)
    first = manager.observe_frame([observation(10, 3, (100, 100, 130, 190))],
                                  frame_number=1, observed_at=2.0, frame_size=(640, 360))
    manager.observe_frame([], frame_number=2, observed_at=2.25, frame_size=(640, 360))
    later = manager.observe_frame([observation(10, 3, (150, 100, 180, 190))],
                                  frame_number=3, observed_at=2.5, frame_size=(640, 360))
    assert later.tracks[0].canonical_id == first.tracks[0].canonical_id


def test_late_old_raw_id_cannot_duplicate_an_identity_after_handoff():
    manager = create_manager(recovery_seconds=1.5, recovery_distance_ratio=0.04)
    bbox = (100, 100, 130, 190)
    first = manager.observe_frame([observation(10, 3, bbox)],
                                  frame_number=1, observed_at=2.0, frame_size=(640, 360))
    handed_off = manager.observe_frame([observation(99, 3, bbox)],
                                       frame_number=2, observed_at=2.25, frame_size=(640, 360))
    both = manager.observe_frame([observation(10, 3, bbox), observation(99, 3, bbox)],
                                  frame_number=3, observed_at=2.5, frame_size=(640, 360))
    assert handed_off.tracks[0].canonical_id == both.tracks[1].canonical_id == first.tracks[0].canonical_id
    assert both.tracks[0].canonical_id != first.tracks[0].canonical_id


def test_recovery_across_same_view_at_a_different_resolution():
    manager = create_manager(recovery_seconds=1.5, recovery_distance_ratio=0.04)
    first = manager.observe_frame([observation(10, 3, (100, 100, 140, 190))], frame_number=1,
                                  observed_at=2.0, frame_size=(640, 360))
    later = manager.observe_frame([observation(90, 3, (300, 300, 420, 570))], frame_number=3,
                                  observed_at=3.0, frame_size=(1920, 1080))
    assert later.tracks[0].canonical_id == first.tracks[0].canonical_id


def test_velocity_prediction_recovers_moving_track_beyond_static_distance():
    manager = create_manager(recovery_seconds=2.0, recovery_distance_ratio=0.04)
    for step in range(8):
        x = 100.0 + step * 15.0
        first = manager.observe_frame(
            [observation(10, 3, (x, 100.0, x + 30.0, 180.0))],
            frame_number=step + 1,
            observed_at=1.0 + step * 0.2,
            frame_size=(640, 360),
        )
    # Gap of 0.8s (~60px further right, exceeding static 29.4px threshold with zero IoU).
    x_reappear = 100.0 + 7 * 15.0 + 52.0
    recovered = manager.observe_frame(
        [observation(99, 3, (x_reappear, 100.0, x_reappear + 30.0, 180.0))],
        frame_number=15,
        observed_at=1.0 + 7 * 0.2 + 0.8,
        frame_size=(640, 360),
    )
    assert recovered.tracks[0].canonical_id == first.tracks[0].canonical_id


def test_velocity_prediction_clamps_runaway_extrapolation_and_resets_after_gap():
    manager = create_manager(recovery_seconds=1.0, recovery_distance_ratio=0.04)
    manager.observe_frame([observation(10, 3, (50.0, 100.0, 80.0, 180.0))],
                          frame_number=1, observed_at=1.0, frame_size=(640, 360))
    manager.observe_frame([observation(10, 3, (170.0, 100.0, 200.0, 180.0))],
                          frame_number=2, observed_at=1.2, frame_size=(640, 360))
    # Extrapolation cap (2 * 29.4px) prevents matching a far jump to x=450 within window.
    blocked = manager.observe_frame([observation(99, 3, (450.0, 100.0, 480.0, 180.0))],
                                    frame_number=5, observed_at=2.0, frame_size=(640, 360))
    assert blocked.tracks[0].canonical_id == 2
    # Velocity resets cleanly after a gap exceeding recovery_seconds.
    reset = manager.observe_frame([observation(10, 3, (50.0, 100.0, 80.0, 180.0))],
                                  frame_number=10, observed_at=5.0, frame_size=(640, 360))
    assert manager._tracks[reset.tracks[0].canonical_id].velocity_norm == (0.0, 0.0)
