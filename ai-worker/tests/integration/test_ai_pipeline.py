from __future__ import annotations

from collections import deque

import numpy as np

from app.detection.detector import Detection
from app.pipeline import AIPipeline
from app.tracking.track_state_manager import PersonMotoRules, TrackStateManager
from app.tracking.tracker import TrackedObject
from app.zones.zone_manager import Zone, ZoneManager


class FakeDetector:
    def detect(self, frame: np.ndarray) -> list[Detection]:
        return [
            Detection((5.0, 0.0, 15.0, 20.0), 0.91, 3, "person"),
            Detection((0.0, 10.0, 20.0, 30.0), 0.95, 0, "moto"),
        ]


class FakeTracker:
    def __init__(self) -> None:
        self.received_class_ids: list[int] = []

    def update(
        self,
        xyxy: np.ndarray,
        confidences: np.ndarray,
        class_ids: np.ndarray,
    ) -> list[TrackedObject]:
        self.received_class_ids = class_ids.tolist()
        return [
            TrackedObject(30, tuple(xyxy[0]), float(confidences[0]), 3, "person", (10.0, 20.0), deque()),
            TrackedObject(40, tuple(xyxy[1]), float(confidences[1]), 0, "moto", (10.0, 30.0), deque()),
        ]

    def reset(self) -> None:
        pass


def create_state_manager() -> TrackStateManager:
    return TrackStateManager(
        class_names={0: "moto", 1: "truck", 2: "bus", 3: "person", 4: "car"},
        class_groups={0: "two_wheelers", 1: "four_wheelers", 2: "four_wheelers", 3: "people", 4: "four_wheelers"},
        class_vote_window=3,
        id_recovery_window_frames=30,
        id_recovery_iou_threshold=0.30,
        id_recovery_distance_pixels=80,
        person_moto_rules=PersonMotoRules(True, 80, 0.30, 2, 2),
    )


def test_pipeline_connects_detection_tracking_state_and_roi_without_duplicates() -> None:
    tracker = FakeTracker()
    zone_manager = ZoneManager(
        [
            Zone(
                zone_id="front-yard",
                name="Front yard",
                rule_type="intrusion",
                polygon=((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)),
                groups_watched=frozenset({"people", "two_wheelers"}),
            )
        ]
    )
    pipeline = AIPipeline(FakeDetector(), tracker, create_state_manager(), zone_manager)
    frame = np.zeros((100, 100, 3), dtype=np.uint8)

    first = pipeline.process_frame(frame, frame_number=1, observed_at=1.0)
    confirmed = pipeline.process_frame(frame, frame_number=2, observed_at=2.0)

    assert first.detection_count == 2
    assert tracker.received_class_ids == [3, 0]
    assert len(confirmed.state.tracks) == 2
    assert [entity.semantic_class for entity in confirmed.state.entities] == ["person_moto"]
    assert len(confirmed.roi_matches) == 1
    assert confirmed.roi_matches[0].zone_ids == ("front-yard",)
