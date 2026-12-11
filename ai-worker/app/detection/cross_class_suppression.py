"""Track-aware cross-class overlap suppression for detector post-processing."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.config.postprocess_config import CrossClassSuppressionConfig
from app.detection.detector import Detection
from app.geometry.geometry import Bbox, calculate_iou, calculate_overlap_ratio
from app.tracking.track_state_manager import TrackSnapshot


@dataclass(slots=True)
class _TrackMemory:
    canonical_id: int
    class_name: str
    bbox: Bbox
    age: int
    last_frame: int


class TrackAwareCrossClassSuppressor:
    """Suppress duplicate opposite-class detections and brief class flips on active tracks."""

    def __init__(
        self,
        config: CrossClassSuppressionConfig,
        class_names: dict[int, str],
    ) -> None:
        self.config = config
        self._class_id_by_name = {name: class_id for class_id, name in class_names.items()}
        self._pair_set = frozenset(config.class_pairs)
        self._tracks: dict[int, _TrackMemory] = {}

    def reset(self) -> None:
        """Clear accumulated track history when a camera session resets."""

        self._tracks.clear()

    def observe_tracks(
        self,
        observed_tracks: Sequence[TrackSnapshot],
        *,
        frame_number: int,
    ) -> None:
        """Update bounded per-track class memory after observing tracked entities."""

        if not self.config.enabled:
            return

        for track in observed_tracks:
            previous = self._tracks.get(track.canonical_id)
            if previous is not None and previous.age >= self.config.mature_track_lock_frames:
                class_name = previous.class_name
                age = previous.age + (1 if track.stable_class_name == class_name else 0)
            else:
                class_name = track.stable_class_name
                age = (
                    previous.age + 1
                    if previous is not None and previous.class_name == class_name
                    else 1
                )
            self._tracks[track.canonical_id] = _TrackMemory(
                canonical_id=track.canonical_id,
                class_name=class_name,
                bbox=track.bbox,
                age=age,
                last_frame=frame_number,
            )

        self._tracks = {
            canonical_id: entry
            for canonical_id, entry in self._tracks.items()
            if frame_number - entry.last_frame <= self.config.track_grace_frames
        }

    def _recent_established(self, frame_number: int) -> list[_TrackMemory]:
        return [
            entry
            for entry in self._tracks.values()
            if entry.age >= self.config.min_established_track_frames
            and 0 <= frame_number - entry.last_frame <= self.config.track_grace_frames
        ]

    def _matches_track(self, bbox: Bbox, track_bbox: Bbox) -> bool:
        return (
            calculate_iou(bbox, track_bbox) >= self.config.track_match_iou_threshold
            or calculate_overlap_ratio(bbox, track_bbox) >= self.config.track_match_overlap_ratio
        )

    def _matched_age(self, bbox: Bbox, class_name: str, recent: list[_TrackMemory]) -> int:
        best_age = 0
        for entry in recent:
            if entry.class_name == class_name and self._matches_track(bbox, entry.bbox):
                best_age = max(best_age, entry.age)
        return best_age

    def _relabel_temporary_flips(
        self,
        detections: list[Detection],
        recent: list[_TrackMemory],
    ) -> list[Detection]:
        if not self.config.relabel_single_class_flips or not recent:
            return list(detections)

        indexed = sorted(enumerate(detections), key=lambda item: item[1].confidence, reverse=True)
        claimed_tracks: set[int] = set()
        remapped: dict[int, Detection] = {}

        for index, det in indexed:
            if self._matched_age(det.bbox, det.class_name, recent) > 0:
                remapped[index] = det
                continue

            best_entry: _TrackMemory | None = None
            best_iou = 0.0
            for entry in recent:
                if entry.canonical_id in claimed_tracks:
                    continue
                if frozenset((entry.class_name, det.class_name)) not in self._pair_set:
                    continue
                if entry.class_name not in self._class_id_by_name:
                    continue
                has_same_class_det = any(
                    other.class_name == entry.class_name and self._matches_track(other.bbox, entry.bbox)
                    for other in detections
                )
                if has_same_class_det:
                    continue
                iou = calculate_iou(det.bbox, entry.bbox)
                if iou >= self.config.same_box_iou_threshold and (
                    best_entry is None or (entry.age, iou) > (best_entry.age, best_iou)
                ):
                    best_entry = entry
                    best_iou = iou

            if best_entry is not None:
                claimed_tracks.add(best_entry.canonical_id)
                remapped[index] = Detection(
                    bbox=det.bbox,
                    confidence=det.confidence,
                    class_id=self._class_id_by_name[best_entry.class_name],
                    class_name=best_entry.class_name,
                )
            else:
                remapped[index] = det

        return [remapped[i] for i in range(len(detections))]

    def filter_detections(
        self,
        detections: list[Detection],
        *,
        frame_number: int,
    ) -> list[Detection]:
        """Filter duplicate cross-class boxes while preserving independent tracks."""

        if not self.config.enabled or not self._pair_set or len(detections) == 0:
            return list(detections)

        recent = self._recent_established(frame_number)
        adjusted = self._relabel_temporary_flips(detections, recent)
        if len(adjusted) <= 1:
            return adjusted

        ranked = sorted(
            adjusted,
            key=lambda det: (
                1 if (age := self._matched_age(det.bbox, det.class_name, recent)) > 0 else 0,
                age,
                det.confidence,
            ),
            reverse=True,
        )

        kept: list[Detection] = []
        for candidate in ranked:
            candidate_age = self._matched_age(candidate.bbox, candidate.class_name, recent)
            if self._is_suppressed(candidate, candidate_age, kept, recent):
                continue
            kept.append(candidate)
        return kept

    def _is_suppressed(
        self,
        candidate: Detection,
        candidate_age: int,
        kept: list[Detection],
        recent: list[_TrackMemory],
    ) -> bool:
        for existing in kept:
            if existing.class_name == candidate.class_name:
                continue
            if frozenset((existing.class_name, candidate.class_name)) not in self._pair_set:
                continue
            if calculate_iou(existing.bbox, candidate.bbox) >= self.config.same_box_iou_threshold:
                return True
            if candidate_age == 0:
                existing_age = self._matched_age(existing.bbox, existing.class_name, recent)
                if (
                    existing_age > 0
                    and calculate_overlap_ratio(existing.bbox, candidate.bbox)
                    >= self.config.containment_overlap_ratio
                ):
                    exempt_conf = self.config.containment_exempt_confidence(
                        candidate.class_name, existing.class_name
                    )
                    if exempt_conf is None or candidate.confidence < exempt_conf:
                        return True
        return False

