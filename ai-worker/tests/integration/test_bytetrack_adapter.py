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
    assert first[0].track_id == second[0].track_id
    assert second[0].class_id == 0
    assert second[0].class_name == "moto"
    assert len(second[0].history) == 2
