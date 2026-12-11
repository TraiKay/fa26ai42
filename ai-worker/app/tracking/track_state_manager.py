"""Canonical track state and derived semantic associations."""

from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
from math import hypot, isfinite

from app.geometry.geometry import Bbox, Point, calculate_iou, calculate_overlap_ratio, get_bbox_anchor


@dataclass(frozen=True, slots=True)
class PersonMotoRules:
    enabled: bool
    max_distance_pixels: float
    minimum_overlap_ratio: float
    confirmation_frames: int
    release_frames: int

    def __post_init__(self) -> None:
        if self.max_distance_pixels < 0:
            raise ValueError("max_distance_pixels cannot be negative")
        if not 0 <= self.minimum_overlap_ratio <= 1:
            raise ValueError("minimum_overlap_ratio must be in 0..1")
        if self.confirmation_frames < 1 or self.release_frames < 1:
            raise ValueError("association frame thresholds must be positive")


@dataclass(frozen=True, slots=True)
class RawTrackObservation:
    raw_track_id: int
    bbox: Bbox
    confidence: float
    class_id: int


@dataclass(frozen=True, slots=True)
class TrackSnapshot:
    canonical_id: int
    bbox: Bbox
    confidence: float
    stable_class_id: int
    stable_class_name: str
    group: str
    foot_point: Point
    class_votes: dict[int, int]
    raw_track_ids: frozenset[int]


@dataclass(frozen=True, slots=True)
class SemanticEntity:
    canonical_id: int
    semantic_class: str
    group: str
    bbox: Bbox
    foot_point: Point
    confidence: float
    member_canonical_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class FrameTrackState:
    tracks: tuple[TrackSnapshot, ...]
    entities: tuple[SemanticEntity, ...]
    observed_tracks: tuple[TrackSnapshot, ...] = ()


@dataclass(slots=True)
class _CanonicalTrack:
    canonical_id: int
    first_frame_number: int
    last_frame_number: int
    first_observed_at: float
    last_observed_at: float
    bbox: Bbox
    confidence: float
    stable_class_id: int
    class_vote_window: int
    frame_size: tuple[int, int] | None = None
    last_foot_norm: Point | None = None
    velocity_norm: Point = (0.0, 0.0)
    class_history: deque[int] = field(init=False)
    raw_track_ids: set[int] = field(default_factory=set)

    def __post_init__(self) -> None:
        self.class_history = deque(maxlen=self.class_vote_window)

    def observe(
        self,
        observation: RawTrackObservation,
        frame_number: int,
        observed_at: float,
        frame_size: tuple[int, int] | None = None,
        velocity_window: float | None = None,
    ) -> None:
        if frame_number < self.last_frame_number:
            raise ValueError("frame_number cannot move backwards")
        if observed_at < self.last_observed_at:
            raise ValueError("observed_at cannot move backwards")
        if frame_size is not None and min(frame_size) > 0:
            width, height = frame_size
            foot_x, foot_y = get_bbox_anchor(observation.bbox)
            foot_norm = (foot_x / width, foot_y / height)
            dt = observed_at - self.last_observed_at
            if self.last_foot_norm is not None and dt > 1e-6 and (
                velocity_window is None or dt <= velocity_window
            ):
                inst_vx = (foot_norm[0] - self.last_foot_norm[0]) / dt
                inst_vy = (foot_norm[1] - self.last_foot_norm[1]) / dt
                self.velocity_norm = (
                    0.65 * self.velocity_norm[0] + 0.35 * inst_vx,
                    0.65 * self.velocity_norm[1] + 0.35 * inst_vy,
                )
            elif self.last_foot_norm is not None and velocity_window is not None and dt > velocity_window:
                self.velocity_norm = (0.0, 0.0)
            self.last_foot_norm = foot_norm
        self.last_frame_number = frame_number
        self.last_observed_at = observed_at
        self.bbox = observation.bbox
        self.confidence = observation.confidence
        self.raw_track_ids.add(observation.raw_track_id)
        self.class_history.append(observation.class_id)
        counts = Counter(self.class_history)
        maximum = max(counts.values())
        tied = {class_id for class_id, count in counts.items() if count == maximum}
        if self.stable_class_id not in tied:
            self.stable_class_id = next(
                class_id for class_id in self.class_history if class_id in tied
            )


@dataclass(slots=True)
class _AssociationState:
    person_canonical_id: int
    moto_canonical_id: int
    confirmation_hits: int = 0
    missing_frames: int = 0
    confirmed: bool = False


class TrackStateManager:
    """Map transient tracker IDs to canonical tracks and semantic entities."""

    def __init__(
        self,
        *,
        class_names: dict[int, str],
        class_groups: dict[int, str],
        class_vote_window: int,
        id_recovery_window_frames: int,
        id_recovery_iou_threshold: float,
        id_recovery_distance_pixels: float,
        person_moto_rules: PersonMotoRules,
        recovery_seconds: float | None = None,
        recovery_distance_ratio: float | None = None,
    ) -> None:
        if class_vote_window < 1:
            raise ValueError("class_vote_window must be positive")
        if id_recovery_window_frames < 0:
            raise ValueError("id_recovery_window_frames cannot be negative")
        if not 0 <= id_recovery_iou_threshold <= 1:
            raise ValueError("id_recovery_iou_threshold must be in 0..1")
        if id_recovery_distance_pixels < 0:
            raise ValueError("id_recovery_distance_pixels cannot be negative")
        if (recovery_seconds is None) != (recovery_distance_ratio is None):
            raise ValueError("time-based recovery requires seconds and normalized distance")
        if recovery_seconds is not None and not (isfinite(recovery_seconds) and recovery_seconds > 0):
            raise ValueError("recovery_seconds must be finite and positive")
        if recovery_distance_ratio is not None and not 0 < recovery_distance_ratio <= 1:
            raise ValueError("recovery_distance_ratio must be in (0, 1]")
        self.class_names = dict(class_names)
        self.class_groups = dict(class_groups)
        self.class_vote_window = class_vote_window
        self.id_recovery_window_frames = id_recovery_window_frames
        self.id_recovery_iou_threshold = id_recovery_iou_threshold
        self.id_recovery_distance_pixels = id_recovery_distance_pixels
        self.person_moto_rules = person_moto_rules
        self.recovery_seconds = recovery_seconds
        self.recovery_distance_ratio = recovery_distance_ratio
        self._last_observed_at: float | None = None
        self._next_canonical_id = 1
        self._raw_to_canonical: dict[int, int] = {}
        self._tracks: dict[int, _CanonicalTrack] = {}
        self._associations: dict[tuple[int, int], _AssociationState] = {}

    def observe_frame(
        self,
        observations: list[RawTrackObservation],
        *,
        frame_number: int,
        observed_at: float,
        frame_size: tuple[int, int] | None = None,
    ) -> FrameTrackState:
        if self.recovery_seconds is not None:
            if frame_size is None or min(frame_size) <= 0:
                raise ValueError("time-based recovery requires positive frame dimensions")
            if not isfinite(observed_at) or (
                self._last_observed_at is not None and observed_at < self._last_observed_at
            ):
                raise ValueError("tracking timestamp must be finite and nondecreasing")
            self._last_observed_at = observed_at

        active_raw_ids = {observation.raw_track_id for observation in observations}
        self._raw_to_canonical = {
            raw_id: canonical_id
            for raw_id, canonical_id in self._raw_to_canonical.items()
            if (raw_id in active_raw_ids if self.recovery_seconds is None
                else observed_at - self._tracks[canonical_id].last_observed_at <= self.recovery_seconds)
        }

        if any(observation.class_id not in self.class_names for observation in observations):
            raise ValueError("unknown class_id in track observations")
        recovered = self._recover_by_time(observations, observed_at, frame_size) if self.recovery_seconds is not None else {}

        current_tracks: list[_CanonicalTrack] = []
        for observation in observations:
            canonical_id = self._raw_to_canonical.get(observation.raw_track_id)
            if canonical_id is None:
                canonical_id = (
                    self._recover(observation, frame_number)
                    if self.recovery_seconds is None else recovered.get(observation.raw_track_id)
                )
                if canonical_id is None:
                    canonical_id = self._create_track(observation, frame_number, observed_at)
                self._raw_to_canonical[observation.raw_track_id] = canonical_id
            track = self._tracks[canonical_id]
            track.observe(
                observation,
                frame_number,
                observed_at,
                frame_size=frame_size,
                velocity_window=self.recovery_seconds,
            )
            track.frame_size = frame_size
            current_tracks.append(track)

        observed_tracks = snapshots = tuple(self._snapshot(track) for track in current_tracks)
        entities = self._build_entities(snapshots)
        # A confirmed person_moto keeps the motorbike canonical ID through the
        # existing partial-occlusion grace period. Consumers still need its base
        # snapshot even when only the person was observed in this frame.
        missing_bases = {entity.canonical_id for entity in entities} - {
            snapshot.canonical_id for snapshot in snapshots
        }
        snapshots += tuple(self._snapshot(self._tracks[canonical_id])
                           for canonical_id in sorted(missing_bases))
        if self.recovery_seconds is not None:
            # Keep a temporarily absent raw ID until its recovery window expires.
            # A geometric handoff retires the previous raw ID for that canonical track.
            current_ids = {track.canonical_id for track in current_tracks}
            self._raw_to_canonical = {
                raw_id: canonical_id
                for raw_id, canonical_id in self._raw_to_canonical.items()
                if raw_id in active_raw_ids or canonical_id not in current_ids
            }
            # Keep the base snapshots that a confirmed person_moto can still use.
            associated_ids = {canonical_id for pair in self._associations for canonical_id in pair}
            self._tracks = {
                canonical_id: track for canonical_id, track in self._tracks.items()
                if canonical_id in associated_ids or observed_at - track.last_observed_at <= self.recovery_seconds
            }
        return FrameTrackState(tracks=snapshots, entities=entities, observed_tracks=observed_tracks)

    def _create_track(
        self,
        observation: RawTrackObservation,
        frame_number: int,
        observed_at: float,
    ) -> int:
        canonical_id = self._next_canonical_id
        self._next_canonical_id += 1
        self._tracks[canonical_id] = _CanonicalTrack(
            canonical_id=canonical_id,
            first_frame_number=frame_number,
            last_frame_number=frame_number,
            first_observed_at=observed_at,
            last_observed_at=observed_at,
            bbox=observation.bbox,
            confidence=observation.confidence,
            stable_class_id=observation.class_id,
            class_vote_window=self.class_vote_window,
        )
        return canonical_id

    def _recover(
        self,
        observation: RawTrackObservation,
        frame_number: int,
    ) -> int | None:
        active_canonical_ids = set(self._raw_to_canonical.values())
        new_point = get_bbox_anchor(observation.bbox)
        candidates: list[tuple[float, float, int]] = []
        for canonical_id, track in self._tracks.items():
            if canonical_id in active_canonical_ids:
                continue
            if frame_number - track.last_frame_number > self.id_recovery_window_frames:
                continue
            if track.stable_class_id != observation.class_id:
                continue
            iou = calculate_iou(track.bbox, observation.bbox)
            old_point = get_bbox_anchor(track.bbox)
            distance = hypot(new_point[0] - old_point[0], new_point[1] - old_point[1])
            if (
                iou >= self.id_recovery_iou_threshold
                or distance <= self.id_recovery_distance_pixels
            ):
                candidates.append((-iou, distance, canonical_id))
        return min(candidates)[2] if candidates else None

    def _recover_by_time(
        self,
        observations: list[RawTrackObservation],
        observed_at: float,
        frame_size: tuple[int, int] | None,
    ) -> dict[int, int]:
        assert frame_size is not None and self.recovery_seconds is not None
        assert self.recovery_distance_ratio is not None
        width, height = frame_size
        distance_limit = self.recovery_distance_ratio * hypot(width, height)
        assigned = {self._raw_to_canonical[item.raw_track_id] for item in observations
                    if item.raw_track_id in self._raw_to_canonical}
        recent = [track for track in self._tracks.values() if track.canonical_id not in assigned
                  and observed_at - track.last_observed_at <= self.recovery_seconds]
        candidates: dict[int, list[int]] = {}
        requests: Counter[int] = Counter()
        for item in observations:
            if item.raw_track_id in self._raw_to_canonical:
                continue
            new_point = get_bbox_anchor(item.bbox)
            matches: list[int] = []
            for track in recent:
                if track.stable_class_id != item.class_id:
                    continue
                assert track.frame_size is not None
                old_width, old_height = track.frame_size
                x1, y1, x2, y2 = track.bbox
                old_bbox = (x1 * width / old_width, y1 * height / old_height,
                            x2 * width / old_width, y2 * height / old_height)
                old_point = get_bbox_anchor(old_bbox)
                dt = max(0.0, observed_at - track.last_observed_at)
                pred_dx = track.velocity_norm[0] * width * dt
                pred_dy = track.velocity_norm[1] * height * dt
                pred_shift = hypot(pred_dx, pred_dy)
                max_extrapolation = 2.0 * distance_limit
                if pred_shift > max_extrapolation > 0:
                    scale = max_extrapolation / pred_shift
                    pred_dx *= scale
                    pred_dy *= scale
                pred_bbox = (
                    old_bbox[0] + pred_dx,
                    old_bbox[1] + pred_dy,
                    old_bbox[2] + pred_dx,
                    old_bbox[3] + pred_dy,
                )
                pred_point = (old_point[0] + pred_dx, old_point[1] + pred_dy)
                distance = min(
                    hypot(new_point[0] - old_point[0], new_point[1] - old_point[1]),
                    hypot(new_point[0] - pred_point[0], new_point[1] - pred_point[1]),
                )
                iou = max(
                    calculate_iou(old_bbox, item.bbox),
                    calculate_iou(pred_bbox, item.bbox),
                )
                if iou >= self.id_recovery_iou_threshold or distance <= distance_limit:
                    matches.append(track.canonical_id)
            candidates[item.raw_track_id] = matches
            requests.update(matches)
        # Require a unique match in both directions, independent of observation order.
        return {raw_id: matches[0] for raw_id, matches in candidates.items()
                if len(matches) == 1 and requests[matches[0]] == 1}

    def _snapshot(self, track: _CanonicalTrack) -> TrackSnapshot:
        class_id = track.stable_class_id
        return TrackSnapshot(
            canonical_id=track.canonical_id,
            bbox=track.bbox,
            confidence=track.confidence,
            stable_class_id=class_id,
            stable_class_name=self.class_names[class_id],
            group=self.class_groups[class_id],
            foot_point=get_bbox_anchor(track.bbox),
            class_votes=dict(Counter(track.class_history)),
            raw_track_ids=frozenset(track.raw_track_ids),
        )

    @staticmethod
    def _entity_from_track(track: TrackSnapshot) -> SemanticEntity:
        return SemanticEntity(
            canonical_id=track.canonical_id,
            semantic_class=track.stable_class_name,
            group=track.group,
            bbox=track.bbox,
            foot_point=track.foot_point,
            confidence=track.confidence,
            member_canonical_ids=(track.canonical_id,),
        )

    @staticmethod
    def _overlap_ratio(box1: Bbox, box2: Bbox) -> float:
        return calculate_overlap_ratio(box1, box2)

    def _build_entities(
        self,
        snapshots: tuple[TrackSnapshot, ...],
    ) -> tuple[SemanticEntity, ...]:
        rules = self.person_moto_rules
        if not rules.enabled:
            return tuple(self._entity_from_track(snapshot) for snapshot in snapshots)

        by_id = {snapshot.canonical_id: snapshot for snapshot in snapshots}
        people = [snapshot for snapshot in snapshots if snapshot.stable_class_name == "person"]
        motos = [snapshot for snapshot in snapshots if snapshot.stable_class_name == "moto"]
        reserved_ids = {
            member_id
            for state in self._associations.values()
            if state.confirmed
            for member_id in (state.person_canonical_id, state.moto_canonical_id)
        }
        candidates: list[tuple[float, float, TrackSnapshot, TrackSnapshot]] = []
        for person in people:
            for moto in motos:
                pair = (person.canonical_id, moto.canonical_id)
                if (
                    (person.canonical_id in reserved_ids or moto.canonical_id in reserved_ids)
                    and pair not in self._associations
                ):
                    continue
                distance = hypot(
                    person.foot_point[0] - moto.foot_point[0],
                    person.foot_point[1] - moto.foot_point[1],
                )
                overlap = self._overlap_ratio(person.bbox, moto.bbox)
                if (
                    distance <= rules.max_distance_pixels
                    and overlap >= rules.minimum_overlap_ratio
                ):
                    candidates.append((-overlap, distance, person, moto))

        matched_pairs: set[tuple[int, int]] = set()
        matched_members: set[int] = set()
        for _, _, person, moto in sorted(
            candidates,
            key=lambda item: (
                0
                if (item[2].canonical_id, item[3].canonical_id) in self._associations
                and self._associations[(item[2].canonical_id, item[3].canonical_id)].confirmed
                else 1,
                item[0],
                item[1],
                item[2].canonical_id,
                item[3].canonical_id,
            ),
        ):
            if person.canonical_id in matched_members or moto.canonical_id in matched_members:
                continue
            pair = (person.canonical_id, moto.canonical_id)
            state = self._associations.setdefault(
                pair,
                _AssociationState(person.canonical_id, moto.canonical_id),
            )
            state.confirmation_hits += 1
            state.missing_frames = 0
            if state.confirmation_hits >= rules.confirmation_frames:
                state.confirmed = True
            matched_pairs.add(pair)
            matched_members.update(pair)

        for pair, state in list(self._associations.items()):
            if pair in matched_pairs:
                continue
            if not state.confirmed:
                del self._associations[pair]
                continue
            state.missing_frames += 1
            if state.missing_frames >= rules.release_frames:
                del self._associations[pair]

        suppressed_ids: set[int] = set()
        entities: list[SemanticEntity] = []
        for state in self._associations.values():
            if not state.confirmed:
                continue
            if (
                state.person_canonical_id not in by_id
                and state.moto_canonical_id not in by_id
            ):
                continue
            person = self._snapshot(self._tracks[state.person_canonical_id])
            moto = self._snapshot(self._tracks[state.moto_canonical_id])
            bbox = (
                min(person.bbox[0], moto.bbox[0]),
                min(person.bbox[1], moto.bbox[1]),
                max(person.bbox[2], moto.bbox[2]),
                max(person.bbox[3], moto.bbox[3]),
            )
            entities.append(
                SemanticEntity(
                    canonical_id=moto.canonical_id,
                    semantic_class="person_moto",
                    group="two_wheelers",
                    bbox=bbox,
                    foot_point=get_bbox_anchor(moto.bbox),
                    confidence=min(person.confidence, moto.confidence),
                    member_canonical_ids=(person.canonical_id, moto.canonical_id),
                )
            )
            suppressed_ids.update((person.canonical_id, moto.canonical_id))

        entities.extend(
            self._entity_from_track(snapshot)
            for snapshot in snapshots
            if snapshot.canonical_id not in suppressed_ids
        )
        return tuple(entities)

    def reset(self) -> None:
        self._next_canonical_id = 1
        self._last_observed_at = None
        self._raw_to_canonical.clear()
        self._tracks.clear()
        self._associations.clear()
