import numpy as np
import pytest

from app.tracking.tracker import ByteTrackTracker


@pytest.mark.integration
def test_bytetrack_adapter_keeps_id_and_raw_class_across_frames() -> None:
    tracker = ByteTrackTracker(
        class_names={0: "moto", 1: "truck", 2: "bus", 3: "person", 4: "car"},
        track_high_threshold=0.5,
        track_low_threshold=0.1,
        new_track_threshold=0.6,
        track_buffer_frames=30,
        match_threshold=0.8,
        history_length=10,
    )

    first = tracker.update(
        np.asarray([[0.0, 0.0, 20.0, 20.0]], dtype=np.float32),
        np.asarray([0.9], dtype=np.float32),
        np.asarray([0], dtype=np.int64),
    )
    second = tracker.update(
        np.asarray([[1.0, 0.0, 21.0, 20.0]], dtype=np.float32),
        np.asarray([0.88], dtype=np.float32),
        np.asarray([0], dtype=np.int64),
    )

    assert len(first) == 1
    assert len(second) == 1
    assert second[0].track_id == first[0].track_id
    assert second[0].class_id == 0
    assert second[0].class_name == "moto"
    assert len(second[0].history) == 2


@pytest.mark.integration
def test_bytetrack_class_aware_isolates_moto_and_person_track_ids() -> None:
    tracker = ByteTrackTracker(
        class_names={0: "moto", 1: "truck", 2: "bus", 3: "person", 4: "car"},
        track_high_threshold=0.45,
        track_low_threshold=0.15,
        new_track_threshold=0.6,
        track_buffer_frames=30,
        match_threshold=0.8,
        class_aware=True,
    )
    box = np.asarray([[200.0, 90.0, 265.0, 230.0]], dtype=np.float32)
    moto_1 = tracker.update(box, np.asarray([0.85], dtype=np.float32), np.asarray([0], dtype=np.int64))
    assert len(moto_1) == 1
    moto_id = moto_1[0].track_id

    # Moto momentarily occluded while person occupies identical bbox must mint a separate person ID.
    person_1 = tracker.update(box, np.asarray([0.85], dtype=np.float32), np.asarray([3], dtype=np.int64))
    assert len(person_1) == 1
    assert person_1[0].class_id == 3
    assert person_1[0].track_id != moto_id

    # When moto returns right after, it reclaims its own original moto ID instead of being lost/mixed.
    moto_2 = tracker.update(box, np.asarray([0.84], dtype=np.float32), np.asarray([0], dtype=np.int64))
    assert len(moto_2) == 1
    assert moto_2[0].track_id == moto_id

    tracker.reset()
    assert tracker.update(np.empty((0, 4), dtype=np.float32), np.empty((0,), dtype=np.float32), np.empty((0,), dtype=np.int64)) == []
