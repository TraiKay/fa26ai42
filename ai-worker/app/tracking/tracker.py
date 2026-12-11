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
        class_aware: bool = False,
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
        self.class_aware = class_aware
        self._histories: dict[int, deque[Point]] = {}
        self._trackers: dict[int, object] = {}
        self._class_track_ids: dict[tuple[int, int], int] = {}
        self._next_raw_id = 1
        self._tracker = None if class_aware else self._tracker_type(self._tracker_args)

    def _allocate_track_id(self, class_id: int, local_track_id: int) -> int:
        key = (class_id, local_track_id)
        track_id = self._class_track_ids.get(key)
        if track_id is None:
            track_id = self._next_raw_id
            self._next_raw_id += 1
            self._class_track_ids[key] = track_id
        return track_id

    def _build_tracked_object(self, row: np.ndarray, *, forced_class_id: int | None = None) -> TrackedObject:
        local_id = int(row[4])
        class_id = int(row[6]) if forced_class_id is None else forced_class_id
        track_id = self._allocate_track_id(class_id, local_id) if self.class_aware else local_id
        bbox = tuple(float(value) for value in row[:4])
        history = self._histories.setdefault(track_id, deque(maxlen=self.history_length))
        foot_point = get_bbox_anchor(bbox)
        history.append(foot_point)
        return TrackedObject(
            track_id=track_id,
            bbox=bbox,
            confidence=float(row[5]),
            class_id=class_id,
            class_name=self.class_names.get(class_id, f"class_{class_id}"),
            foot_point=foot_point,
            history=history,
        )

    def update(
        self,
        xyxy: np.ndarray,
        confidences: np.ndarray,
        class_ids: np.ndarray,
    ) -> list[TrackedObject]:
        """Run ByteTrack and expose raw observations to TrackStateManager."""

        if not self.class_aware:
            assert self._tracker is not None
            tracked = self._tracker.update(
                _TrackerDetections(xyxy=xyxy, conf=confidences, cls=class_ids)
            )
            return [self._build_tracked_object(row) for row in tracked]

        present_classes = {int(value) for value in class_ids.tolist()} if len(class_ids) else set()
        empty_boxes = np.empty((0, 4), dtype=np.float32)
        empty_floats = np.empty((0,), dtype=np.float32)
        empty_classes = np.empty((0,), dtype=np.int64)
        objects: list[TrackedObject] = []
        for class_id in sorted(set(self._trackers) | present_classes):
            tracker = self._trackers.get(class_id)
            if tracker is None:
                tracker = self._tracker_type(self._tracker_args)
                self._trackers[class_id] = tracker
            if class_id in present_classes:
                mask = class_ids == class_id
                detections = _TrackerDetections(
                    xyxy=xyxy[mask],
                    conf=confidences[mask],
                    cls=class_ids[mask],
                )
            else:
                detections = _TrackerDetections(
                    xyxy=empty_boxes,
                    conf=empty_floats,
                    cls=empty_classes,
                )
            for row in tracker.update(detections):
                objects.append(self._build_tracked_object(row, forced_class_id=class_id))
        return objects

    def reset(self) -> None:
        """Reset ByteTrack and local histories."""

        self._tracker = None if self.class_aware else self._tracker_type(self._tracker_args)
        self._trackers.clear()
        self._class_track_ids.clear()
        self._next_raw_id = 1
        self._histories.clear()
