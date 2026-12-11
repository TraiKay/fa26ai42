"""Track compact groups of stationary people within one camera session."""

from collections import deque
from dataclasses import dataclass, field, replace
from itertools import combinations
from math import hypot, isfinite
from uuid import UUID, uuid4

from app.geometry.geometry import Bbox, Point
from app.tracking.track_state_manager import TrackSnapshot


MIN_PEOPLE = 3
TIME_EPSILON = 1e-9


@dataclass(frozen=True, slots=True)
class GatheringSettings:
    enabled: bool
    threshold_seconds: float
    max_group_span_ratio: float
    max_motion_ratio: float
    motion_window_seconds: float
    max_observation_gap_seconds: float
    missing_grace_seconds: float


@dataclass(frozen=True, slots=True)
class GatheringObservation:
    occurrence_id: UUID
    group_id: UUID
    person_track_ids: tuple[int, ...]
    bbox: Bbox
    first_observed_at: float
    started_at: float
    last_observed_at: float
    duration_ms: int
    end_reason: str | None = None


@dataclass(frozen=True, slots=True)
class GatheringFrame:
    visible: tuple[GatheringObservation, ...] = ()
    started: tuple[GatheringObservation, ...] = ()
    ended: tuple[GatheringObservation, ...] = ()


@dataclass(slots=True)
class _Group:
    core_anchors: dict[int, Point]
    first_seen: float
    last_seen: float
    group_id: UUID = field(default_factory=uuid4)
    duration: float = 0.0
    signal: GatheringObservation | None = None


class Gathering:
    def __init__(self, settings: GatheringSettings) -> None:
        self.settings = settings
        self._motion: dict[int, deque[tuple[float, Point]]] = {}
        self._groups: dict[UUID, _Group] = {}
        self._previous_at: float | None = None

    def _stationary_people(self, at: float, points: dict[int, Point], width: int, height: int,
                           motion_limit: float) -> set[int]:
        stationary = set()
        cutoff = at - self.settings.motion_window_seconds
        for track_id, point in points.items():
            history = self._motion.setdefault(track_id, deque())
            if history and at - history[-1][0] > self.settings.max_observation_gap_seconds + TIME_EPSILON:
                history.clear()
            if history and history[-1][0] == at:
                history.pop()
            history.append((at, point))
            # Retain the sample at or immediately preceding the window boundary.
            while len(history) >= 2 and history[1][0] <= cutoff + TIME_EPSILON:
                history.popleft()
            if history[0][0] > cutoff + TIME_EPSILON:
                continue
            xs, ys = zip(*(sample for _, sample in history))
            span = hypot((max(xs) - min(xs)) * width, (max(ys) - min(ys)) * height)
            if span <= motion_limit + TIME_EPSILON:
                stationary.add(track_id)
        return stationary

    def observe(self, at: float, tracks: tuple[TrackSnapshot, ...], frame_size: tuple[int, int]) -> GatheringFrame:
        if not self.settings.enabled:
            return GatheringFrame()
        if not isfinite(at) or (self._previous_at is not None and at < self._previous_at):
            raise ValueError("gathering timestamp must be finite and nondecreasing")
        width, height = frame_size
        if width <= 0 or height <= 0:
            raise ValueError("gathering requires positive frame dimensions")
        ended = self.expire(at).ended
        people = {item.canonical_id: item for item in tracks if item.stable_class_name == "person"}
        points = {track_id: (item.foot_point[0] / width, item.foot_point[1] / height)
                  for track_id, item in people.items()}
        diagonal = hypot(width, height)
        motion = diagonal * self.settings.max_motion_ratio
        max_span = diagonal * self.settings.max_group_span_ratio

        def distance(left: Point, right: Point) -> float:
            return hypot((left[0] - right[0]) * width, (left[1] - right[1]) * height)

        available = self._stationary_people(at, points, width, height, motion)
        neighbors: dict[int, set[int]] = {track_id: set() for track_id in available}
        for left, right in combinations(available, 2):
            if distance(points[left], points[right]) <= max_span + TIME_EPSILON:
                neighbors[left].add(right)
                neighbors[right].add(left)

        def first_trio(ids: set[int]) -> list[int] | None:
            # Seed with a complete trio so a nearby pair cannot hide a valid group.
            for left in sorted(ids):
                adjacent = neighbors[left] & ids
                for right in sorted(candidate for candidate in adjacent if candidate > left):
                    shared = adjacent & neighbors[right]
                    if shared:
                        return [left, right, min(shared)]
            return None

        def partition(ids: set[int]) -> list[list[int]]:
            packs: list[list[int]] = []
            remaining = set(ids)
            while len(remaining) >= MIN_PEOPLE:
                members = first_trio(remaining)
                if members is None:
                    break
                candidates = remaining.intersection(*(neighbors[member] for member in members))
                for track_id in sorted(candidates):
                    if all(member in neighbors[track_id] for member in members):
                        members.append(track_id)
                packs.append(members)
                remaining.difference_update(members)
            return packs

        matched: list[tuple[_Group, list[int]]] = []
        for group in self._groups.values():
            # Original members must stay near their original positions. A group slowly
            # drifting across the scene cannot qualify by passing each short window alone.
            core = {track_id for track_id in available & group.core_anchors.keys()
                    if distance(points[track_id], group.core_anchors[track_id]) <= motion + TIME_EPSILON}
            packs = partition(core)
            if not packs:
                continue
            largest = max(packs, key=len)
            available.difference_update(largest)
            matched.append((group, largest))

        # Reserve the cores first so a person cannot be taken as an extra from another group.
        for track_id in sorted(available):
            for _, members in matched:
                if all(member in neighbors[track_id] for member in members):
                    members.append(track_id)
                    available.remove(track_id)
                    break
        for members in partition(available):
            group = _Group({track_id: points[track_id] for track_id in members}, at, at)
            self._groups[group.group_id] = group
            matched.append((group, members))

        visible, started = [], []
        for group, members in matched:
            interval = at - group.last_seen
            if group.last_seen == self._previous_at and interval <= self.settings.max_observation_gap_seconds + TIME_EPSILON:
                group.duration += interval
            group.last_seen = at
            if group.signal is None and group.duration + TIME_EPSILON < self.settings.threshold_seconds:
                continue
            boxes = [people[track_id].bbox for track_id in members]
            bbox = (min(box[0] for box in boxes), min(box[1] for box in boxes),
                    max(box[2] for box in boxes), max(box[3] for box in boxes))
            previous = group.signal
            group.signal = GatheringObservation(
                occurrence_id=previous.occurrence_id if previous else uuid4(), group_id=group.group_id,
                person_track_ids=tuple(sorted(members)), bbox=bbox, first_observed_at=group.first_seen,
                started_at=previous.started_at if previous else at, last_observed_at=at,
                duration_ms=int((group.duration + TIME_EPSILON) * 1000),
            )
            visible.append(group.signal)
            if previous is None:
                started.append(group.signal)
        self._previous_at = at
        return GatheringFrame(tuple(visible), tuple(started), ended)

    def expire(self, at: float) -> GatheringFrame:
        grace = self.settings.missing_grace_seconds
        self._motion = {track_id: history for track_id, history in self._motion.items()
                        if at - history[-1][0] <= grace + TIME_EPSILON}
        expired = [group_id for group_id, group in self._groups.items() if at - group.last_seen > grace + TIME_EPSILON]
        ended = [self._groups.pop(group_id).signal for group_id in expired]
        return GatheringFrame(ended=tuple(replace(signal, end_reason="group_dispersed")
                                          for signal in ended if signal is not None))

    def finish(self, reason: str = "source_ended") -> GatheringFrame:
        ended = tuple(replace(group.signal, end_reason=reason)
                      for group in self._groups.values() if group.signal is not None)
        self._groups.clear()
        self._motion.clear()
        self._previous_at = None
        return GatheringFrame(ended=ended)
