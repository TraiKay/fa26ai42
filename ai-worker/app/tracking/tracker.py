"""Tracker interface and isolated Supervision ByteTrack adapter."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from app.geometry.geometry import Bbox, Point, get_bbox_anchor


@dataclass(slots=True)
class TrackedObject:
    """One tracked observation with a short position history."""

    track_id: int
    bbox: Bbox
    confidence: float
    class_id: int
    class_name: str
    foot_point: Point
    history: deque[Point] = field(default_factory=deque)


class BaseTracker(ABC):
    """Interface implemented by detection-to-track adapters."""

    @abstractmethod
    def update(
        self,
        xyxy: np.ndarray,
        confidences: np.ndarray,
        class_ids: np.ndarray,
    ) -> list[TrackedObject]:
        """Assign tracker IDs to detections from one frame."""

    @abstractmethod
    def reset(self) -> None:
        """Clear tracker state."""


@dataclass(frozen=True, slots=True)
class _TrackerDetections:
    """Minimal NumPy result shape consumed by Ultralytics BYTETracker."""

    xyxy: np.ndarray
    conf: np.ndarray
    cls: np.ndarray

    @property
    def xywh(self) -> np.ndarray:
        xywh = np.empty_like(self.xyxy)
        xywh[:, 0] = (self.xyxy[:, 0] + self.xyxy[:, 2]) / 2
        xywh[:, 1] = (self.xyxy[:, 1] + self.xyxy[:, 3]) / 2
        xywh[:, 2] = self.xyxy[:, 2] - self.xyxy[:, 0]
        xywh[:, 3] = self.xyxy[:, 3] - self.xyxy[:, 1]
        return xywh

    def __getitem__(self, item: object) -> "_TrackerDetections":
        return _TrackerDetections(
            xyxy=np.asarray(self.xyxy[item]).reshape(-1, 4),
            conf=np.asarray(self.conf[item]).reshape(-1),
            cls=np.asarray(self.cls[item]).reshape(-1),
        )

    def __len__(self) -> int:
        return len(self.xyxy)


class ByteTrackTracker(BaseTracker):
    """Ultralytics ByteTrack adapter with config-owned thresholds."""

    def __init__(
        self,
        class_names: dict[int, str],
        track_high_threshold: float,
        track_low_threshold: float,
        new_track_threshold: float,
        track_buffer_frames: int,
        match_threshold: float,
        history_length: int = 20,
    ) -> None:
        try:
            from ultralytics.trackers.byte_tracker import BYTETracker
            from ultralytics.utils import IterableSimpleNamespace
        except ImportError as error:
            raise RuntimeError(
                "Ultralytics ByteTrack and lap are required to create ByteTrackTracker"
            ) from error

        self._tracker_type = BYTETracker
        self._tracker_args = IterableSimpleNamespace(
            tracker_type="bytetrack",
            track_high_thresh=track_high_threshold,
            track_low_thresh=track_low_threshold,
            new_track_thresh=new_track_threshold,
            track_buffer=track_buffer_frames,
            match_thresh=match_threshold,
            fuse_score=True,
        )
        self.class_names = dict(class_names)
        self.history_length = history_length
        self._histories: dict[int, deque[Point]] = {}
        self._create_tracker()

    def _create_tracker(self) -> None:
        self._tracker = self._tracker_type(self._tracker_args)

    def update(
        self,
        xyxy: np.ndarray,
        confidences: np.ndarray,
        class_ids: np.ndarray,
    ) -> list[TrackedObject]:
        """Run ByteTrack and expose raw observations to TrackStateManager."""

        detections = _TrackerDetections(
            xyxy=xyxy,
            conf=confidences,
            cls=class_ids,
        )
        tracked = self._tracker.update(detections)

        objects: list[TrackedObject] = []
        for row in tracked:
            track_id = int(row[4])
            bbox = tuple(float(value) for value in row[:4])
            confidence = float(row[5])
            class_id = int(row[6])
            history = self._histories.setdefault(track_id, deque(maxlen=self.history_length))
            foot_point = get_bbox_anchor(bbox)
            history.append(foot_point)
            objects.append(
                TrackedObject(
                    track_id=track_id,
                    bbox=bbox,
                    confidence=confidence,
                    class_id=class_id,
                    class_name=self.class_names.get(class_id, f"class_{class_id}"),
                    foot_point=foot_point,
                    history=history,
                )
            )
        return objects

    def reset(self) -> None:
        """Reset ByteTrack and local histories."""

        self._create_tracker()
        self._histories.clear()
