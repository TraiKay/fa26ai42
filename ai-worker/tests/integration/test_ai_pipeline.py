from __future__ import annotations

from collections import deque
from pathlib import Path

import numpy as np

from app.config.postprocess_config import load_postprocess_config
from app.detection.cross_class_suppression import TrackAwareCrossClassSuppressor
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


def test_pipeline_with_suppressor_prevents_duplicate_moto_and_class_flips() -> None:
    root = Path(__file__).resolve().parents[3]
    cfg = load_postprocess_config(root, valid_class_names={"person", "moto"})
    person_box = (100.0, 60.0, 150.0, 180.0)
    frames = [
        [Detection(person_box, 0.85, 3, "person")] for _ in range(5)
    ] + [
        [Detection(person_box, 0.35, 3, "person"), Detection(person_box, 0.90, 0, "moto")],
        [Detection(person_box, 0.81, 0, "moto")],
    ]

    class SequenceDetector:
        def __init__(self) -> None:
            self._index = 0

        def detect(self, _frame: np.ndarray) -> list[Detection]:
            item = frames[self._index]
            self._index += 1
            return item

    class PreservingTracker:
        def update(
            self,
            xyxy: np.ndarray,
            confidences: np.ndarray,
            class_ids: np.ndarray,
        ) -> list[TrackedObject]:
            return [
                TrackedObject(
                    i + 1,
                    tuple(xyxy[i]),
                    float(confidences[i]),
                    int(class_ids[i]),
                    "person" if int(class_ids[i]) == 3 else "moto",
                    (float(xyxy[i][0] + xyxy[i][2]) / 2.0, float(xyxy[i][3])),
                    deque(),
                )
                for i in range(len(xyxy))
            ]

        def reset(self) -> None:
            pass

    suppressor = TrackAwareCrossClassSuppressor(cfg.cross_class_suppression, {0: "moto", 3: "person"})
    pipeline = AIPipeline(
        SequenceDetector(),
        PreservingTracker(),
        create_state_manager(),
        ZoneManager([]),
        cross_class_suppressor=suppressor,
    )
    frame = np.zeros((200, 200, 3), dtype=np.uint8)
    results = [pipeline.process_frame(frame, frame_number=i + 1, observed_at=float(i + 1)) for i in range(len(frames))]
    for result in results:
        assert [entity.semantic_class for entity in result.state.entities] == ["person"]
    pipeline.reset()
