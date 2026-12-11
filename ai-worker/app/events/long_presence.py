"""Measure confirmed whole-frame presence within a single camera session."""

from dataclasses import dataclass
from math import isfinite
from uuid import UUID, uuid4

from app.geometry.geometry import Bbox
from app.tracking.track_state_manager import TrackSnapshot


@dataclass(frozen=True, slots=True)
class PresenceSettings:
    enabled: bool
    classes: tuple[str, ...]
    threshold_seconds: float
    max_observation_gap_seconds: float
    missing_grace_seconds: float


@dataclass(frozen=True, slots=True)
class PresenceObservation:
    occurrence_id: UUID
    track_id: int
    bbox: Bbox
    first_observed_at: float
    started_at: float
    last_observed_at: float
    duration_ms: int


@dataclass(frozen=True, slots=True)
class PresenceFrame:
    visible: tuple[PresenceObservation, ...] = ()
    started: tuple[PresenceObservation, ...] = ()
    ended: tuple[PresenceObservation, ...] = ()


@dataclass(slots=True)
class _TrackPresence:
    first_observed_at: float
    last_observed_at: float
    duration_seconds: float = 0
    highlighted: PresenceObservation | None = None


class LongPresence:
    def __init__(self, settings: PresenceSettings) -> None:
        self.settings = settings
        self._tracks: dict[int, _TrackPresence] = {}
        self._previous_ids: set[int] = set()
        self._timestamp: float | None = None

    def observe(self, at: float, tracks: tuple[TrackSnapshot, ...]) -> PresenceFrame:
        if not self.settings.enabled:
            return PresenceFrame()
        ended = self.expire(at)
        self._timestamp = at
        current = {track.canonical_id: track for track in tracks if track.stable_class_name in self.settings.classes}
        visible, started = [], []
        for track_id, track in current.items():
            entry = self._tracks.setdefault(track_id, _TrackPresence(at, at))
            interval = at - entry.last_observed_at
            if track_id in self._previous_ids and interval <= self.settings.max_observation_gap_seconds:
                entry.duration_seconds += interval
            entry.last_observed_at = at
            previous = entry.highlighted
            duration_ms = int((entry.duration_seconds + 1e-9) * 1000)
            if previous is None and entry.duration_seconds + 1e-9 < self.settings.threshold_seconds:
                continue
            entry.highlighted = PresenceObservation(
                occurrence_id=previous.occurrence_id if previous else uuid4(),
                track_id=track_id, bbox=track.bbox, first_observed_at=entry.first_observed_at,
                started_at=previous.started_at if previous else at,
                last_observed_at=at, duration_ms=duration_ms,
            )
            visible.append(entry.highlighted)
            if previous is None:
                started.append(entry.highlighted)
        self._previous_ids = set(current)
        return PresenceFrame(tuple(visible), tuple(started), ended)

    def expire(self, at: float) -> tuple[PresenceObservation, ...]:
        if not isfinite(at) or (self._timestamp is not None and at < self._timestamp):
            raise ValueError("presence timestamp must be finite and nondecreasing")
        expired = [track_id for track_id, entry in self._tracks.items()
                   if at - entry.last_observed_at > self.settings.missing_grace_seconds]
        ended = []
        for track_id in expired:
            entry = self._tracks.pop(track_id)
            self._previous_ids.discard(track_id)
            if entry.highlighted is not None:
                ended.append(entry.highlighted)
        return tuple(ended)

    def finish(self) -> tuple[PresenceObservation, ...]:
        ended = tuple(entry.highlighted for entry in self._tracks.values() if entry.highlighted is not None)
        self._tracks.clear()
        self._previous_ids.clear()
        self._timestamp = None
        return ended
