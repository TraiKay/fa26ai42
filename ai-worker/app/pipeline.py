"""Small orchestration seam for detection, tracking, state and ROI lookup."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np

from app.detection.cross_class_suppression import TrackAwareCrossClassSuppressor
from app.detection.detector import Detection
from app.tracking.track_state_manager import (
    FrameTrackState,
    RawTrackObservation,
    SemanticEntity,
    TrackStateManager,
)
from app.tracking.tracker import TrackedObject
from app.zones.zone_manager import ZoneManager


class Detector(Protocol):
    def detect(self, frame: np.ndarray) -> list[Detection]: ...


class Tracker(Protocol):
    def update(
        self,
        xyxy: np.ndarray,
        confidences: np.ndarray,
        class_ids: np.ndarray,
    ) -> list[TrackedObject]: ...

    def reset(self) -> None: ...


@dataclass(frozen=True, slots=True)
class EntityROIMatch:
    entity: SemanticEntity
    zone_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PipelineFrameResult:
    frame_number: int
    observed_at: float
    detection_count: int
    state: FrameTrackState
    roi_matches: tuple[EntityROIMatch, ...]


class AIPipeline:
    """Connect adapters while keeping event rules outside this module."""

    def __init__(
        self,
        detector: Detector,
        tracker: Tracker,
        state_manager: TrackStateManager,
        zone_manager: ZoneManager,
        cross_class_suppressor: TrackAwareCrossClassSuppressor | None = None,
    ) -> None:
        self.detector = detector
        self.tracker = tracker
        self.state_manager = state_manager
        self.zone_manager = zone_manager
        self.cross_class_suppressor = cross_class_suppressor

    def process_frame(
        self,
        frame: np.ndarray,
        *,
        frame_number: int,
        observed_at: float,
        tracking_time_seconds: float | None = None,
    ) -> PipelineFrameResult:
        detections = self.detector.detect(frame)
        if self.cross_class_suppressor is not None:
            detections = self.cross_class_suppressor.filter_detections(
                detections, frame_number=frame_number
            )
        if detections:
            xyxy = np.asarray([detection.bbox for detection in detections], dtype=np.float32)
            confidences = np.asarray(
                [detection.confidence for detection in detections],
                dtype=np.float32,
            )
            class_ids = np.asarray(
                [detection.class_id for detection in detections],
                dtype=np.int64,
            )
        else:
            xyxy = np.empty((0, 4), dtype=np.float32)
            confidences = np.empty((0,), dtype=np.float32)
            class_ids = np.empty((0,), dtype=np.int64)

        tracked = self.tracker.update(xyxy, confidences, class_ids)
        height, width = frame.shape[:2]
        observations = []
        for item in tracked:
            # Kalman predictions can cross the frame boundary at an image edge.
            x1, y1, x2, y2 = (
                min(float(limit), max(0.0, float(value)))
                for value, limit in zip(item.bbox, (width, height, width, height))
            )
            if x2 <= x1 or y2 <= y1:
                continue
            observations.append(RawTrackObservation(
                raw_track_id=item.track_id,
                bbox=(x1, y1, x2, y2),
                confidence=item.confidence,
                class_id=item.class_id,
            ))
        state = self.state_manager.observe_frame(
            observations,
            frame_number=frame_number,
            observed_at=observed_at if tracking_time_seconds is None else tracking_time_seconds,
            frame_size=(width, height),
        )
        if self.cross_class_suppressor is not None:
            self.cross_class_suppressor.observe_tracks(
                state.observed_tracks, frame_number=frame_number
            )
        roi_matches = tuple(
            EntityROIMatch(
                entity=entity,
                zone_ids=tuple(
                    zone.zone_id
                    for zone in self.zone_manager.get_zones_at_point(entity.foot_point)
                ),
            )
            for entity in state.entities
        )
        return PipelineFrameResult(
            frame_number=frame_number,
            observed_at=observed_at,
            detection_count=len(detections),
            state=state,
            roi_matches=roi_matches,
        )

    def reset(self) -> None:
        self.tracker.reset()
        self.state_manager.reset()
        if self.cross_class_suppressor is not None:
            self.cross_class_suppressor.reset()
