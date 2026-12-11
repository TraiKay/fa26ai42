"""Source-timestamp-driven security rules and event lifecycle."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, cast
from uuid import uuid4
from threading import Lock

from app.config.events_config import EventType, EventsConfig
from app.geometry.geometry import Bbox, Point
from app.zones.zone_manager import Zone

EventKey = tuple[str, str, EventType, str]
CooldownKey = tuple[str, str, EventType] | EventKey


class RegionCooldown:
    """Process-local start windows, owned by the camera manager across sessions."""

    def __init__(self) -> None:
        self._until: dict[CooldownKey, float] = {}
        self._lock = Lock()

    def _expire(self, camera_id: str, now: float) -> None:
        # Source clocks are independent across cameras. Never use another
        # camera's advanced timeline to discard this camera's live windows.
        expired = [key for key, until in self._until.items() if key[0] == camera_id and until <= now]
        for key in expired:
            del self._until[key]

    def expire(self, camera_id: str, now: float) -> None:
        with self._lock:
            self._expire(camera_id, now)

    def accept(self, key: CooldownKey, now: float, seconds: float) -> bool:
        with self._lock:
            self._expire(key[0], now)
            if now < self._until.get(key, float("-inf")):
                return False
            self._until[key] = now + seconds
            return True


@dataclass(frozen=True, slots=True)
class EventObservation:
    zone: Zone
    canonical_track_id: str
    class_id: int
    class_name: str
    group: str
    confidence: float
    bbox: Bbox
    foot_point: Point
    semantic_class: str


@dataclass(frozen=True, slots=True)
class EventFrame:
    camera_id: str
    observed_at: float
    observations: tuple[EventObservation, ...]


@dataclass(frozen=True, slots=True)
class EventTransition:
    payload: dict[str, Any]


@dataclass(slots=True)
class _Candidate:
    first_seen_at: float


@dataclass(slots=True)
class _ActiveEvent:
    event_id: str
    started_at: float
    last_observed_at: float
    last_update_at: float
    observation: EventObservation
    fixed_risk: tuple[int, str, dict[str, Any]] | None = None
    config_snapshot_sha256: str | None = None


class SecurityEventEngine:
    """Evaluate ROI observations and emit versioned lifecycle transitions."""

    def __init__(
        self,
        config: EventsConfig,
        *,
        event_id_factory: Callable[[], str] | None = None,
        region_cooldown: RegionCooldown | None = None,
        configuration_checksum: str | None = None,
    ) -> None:
        self.config = config
        self._event_id_factory = event_id_factory or (lambda: str(uuid4()))
        self._last_frame_at: dict[str, float] = {}
        self._presence_started_at: dict[EventKey, float] = {}
        self._candidates: dict[EventKey, _Candidate] = {}
        self._active: dict[EventKey, _ActiveEvent] = {}
        self._cooldown_until: dict[EventKey, float] = {}
        self._region_cooldown = region_cooldown if region_cooldown is not None else RegionCooldown()
        self._explicit_checksum = configuration_checksum is not None
        self._configuration_checksum = configuration_checksum or config.checksum

    def update_policy(self, config: EventsConfig, *, configuration_checksum: str | None = None) -> None:
        """Apply updated policy for future events while keeping active event risk/hash pinned."""
        self.config = config
        if configuration_checksum is not None:
            self._explicit_checksum = True
            self._configuration_checksum = configuration_checksum
        else:
            self._configuration_checksum = config.checksum

    def finish(self, observed_at: float, *, end_reason: str = "rule_disabled") -> tuple[EventTransition, ...]:
        """Explicitly close active events at the actual source timestamp without adding end_grace."""
        for camera_id, previous in list(self._last_frame_at.items()):
            if observed_at < previous:
                raise ValueError("source timestamp cannot move backwards for a camera")
            self._last_frame_at[camera_id] = observed_at
        transitions = tuple(
            self._transition(key, active, "end", observed_at, end_reason=end_reason)
            for key, active in self._active.items()
        )
        self._active.clear()
        self._candidates.clear()
        self._presence_started_at.clear()
        self._cooldown_until.clear()
        return transitions

    def process_frame(self, frame: EventFrame) -> tuple[EventTransition, ...]:
        previous = self._last_frame_at.get(frame.camera_id)
        if previous is not None and frame.observed_at < previous:
            raise ValueError("source timestamp cannot move backwards for a camera")
        self._last_frame_at[frame.camera_id] = frame.observed_at

        transitions: list[EventTransition] = []
        present_keys: set[EventKey] = set()
        qualifying_keys: set[EventKey] = set()
        observations = frame.observations
        regional = self.config.timing.cooldown_scope == "camera_roi_event_type"
        track_start = self.config.timing.cooldown_scope == "camera_session_roi_event_type_track"
        if track_start:
            self._region_cooldown.expire(frame.camera_id, frame.observed_at)
        if regional:
            observations = tuple(sorted(observations, key=lambda item: (
                self._candidates.get((frame.camera_id,item.zone.zone_id,cast(EventType,item.zone.rule_type),item.canonical_track_id), _Candidate(frame.observed_at)).first_seen_at,
                item.canonical_track_id,
            )))
        for observation in observations:
            event_type = cast(EventType, observation.zone.rule_type)
            key = (
                frame.camera_id,
                observation.zone.zone_id,
                event_type,
                observation.canonical_track_id,
            )
            if not self._group_matches(observation):
                continue
            present_keys.add(key)
            self._presence_started_at.setdefault(key, frame.observed_at)
            if not self._condition_is_qualifying(key, observation, frame.observed_at):
                continue
            qualifying_keys.add(key)
            active = self._active.get(key)
            if active is not None:
                active.last_observed_at = frame.observed_at
                active.observation = observation
                if (
                    frame.observed_at - active.last_update_at
                    >= self.config.timing.update_interval_seconds
                ):
                    active.last_update_at = frame.observed_at
                    transitions.append(
                        self._transition(key, active, "update", frame.observed_at)
                    )
                continue
            if frame.observed_at < self._cooldown_until.get(key, float("-inf")):
                continue
            candidate = self._candidates.setdefault(key, _Candidate(frame.observed_at))
            if frame.observed_at - candidate.first_seen_at < self.config.timing.debounce_seconds:
                continue
            if regional and not self._region_cooldown.accept(key[:3], frame.observed_at, self.config.timing.cooldown_seconds):
                continue
            if track_start and not self._region_cooldown.accept(key, frame.observed_at, self.config.timing.cooldown_seconds):
                continue
            event_id = self._event_id_factory()
            active = _ActiveEvent(
                event_id=event_id,
                started_at=frame.observed_at,
                last_observed_at=frame.observed_at,
                last_update_at=frame.observed_at,
                observation=observation,
                config_snapshot_sha256=self._configuration_checksum if self._explicit_checksum else None,
            )
            if self.config.risk.mode == "manual_per_type":
                level = self.config.risk.levels_by_event_type[event_type]
                score = self.config.risk.compatibility_scores[level]
                active.fixed_risk = (score, level, {"version":"1.0.0", "mode":"manual_per_type", "event_type":event_type,
                    "level":level, "configuration_checksum":self._configuration_checksum})
            self._active[key] = active
            self._candidates.pop(key, None)
            transitions.append(self._transition(key, active, "start", frame.observed_at))

        camera_keys = {
            key for key in self._presence_started_at if key[0] == frame.camera_id
        }
        for key in camera_keys - present_keys:
            self._presence_started_at.pop(key, None)
            if key not in self._active:
                self._candidates.pop(key, None)
        for key in present_keys - qualifying_keys:
            if key not in self._active:
                self._candidates.pop(key, None)

        active_camera_keys = {key for key in self._active if key[0] == frame.camera_id}
        for key in active_camera_keys - qualifying_keys:
            active = self._active[key]
            if (
                frame.observed_at - active.last_observed_at
                < self.config.timing.end_grace_seconds
            ):
                continue
            transitions.append(self._transition(key, active, "end", frame.observed_at))
            del self._active[key]
            self._candidates.pop(key, None)
            self._presence_started_at.pop(key, None)
            if not regional and not track_start:
                self._cooldown_until[key] = frame.observed_at + self.config.timing.cooldown_seconds
        return tuple(transitions)

    def _group_matches(self, observation: EventObservation) -> bool:
        zone = observation.zone
        if zone.rule_type == "restricted":
            groups = zone.groups_forbidden or self.config.rules.restricted.default_groups_forbidden
        elif zone.rule_type == "intrusion":
            groups = zone.groups_watched or self.config.rules.intrusion.default_groups_watched
        else:
            groups = zone.groups_watched or self.config.rules.loitering.default_groups_watched
        return observation.group in groups

    def _condition_is_qualifying(
        self,
        key: EventKey,
        observation: EventObservation,
        observed_at: float,
    ) -> bool:
        if observation.zone.rule_type != "loitering":
            return True
        dwell_seconds = float(
            observation.zone.rule_parameters.get(
                "dwell_seconds",
                self.config.rules.loitering.duration_seconds,
            )
        )
        if dwell_seconds <= 0:
            raise ValueError("loitering dwell_seconds must be positive")
        return observed_at - self._presence_started_at[key] >= dwell_seconds

    @staticmethod
    def _iso_timestamp(timestamp: float) -> str:
        return (
            datetime.fromtimestamp(timestamp, timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )

    def _transition(
        self,
        key: EventKey,
        active: _ActiveEvent,
        lifecycle: str,
        occurred_at: float,
        *,
        end_reason: str = "condition_absent_after_grace",
    ) -> EventTransition:
        camera_id, roi_id, event_type, canonical_track_id = key
        observation = active.observation
        base_score = self.config.risk.base_scores[event_type]
        duration_seconds = active.last_observed_at - active.started_at
        bonus_config = self.config.risk.duration_bonus
        duration_bonus = (
            bonus_config.points
            if duration_seconds >= bonus_config.after_seconds
            else 0
        )
        risk_score = min(100, base_score + duration_bonus)
        risk_level = self.config.risk.level_for(risk_score)
        if active.fixed_risk is not None:
            risk_score, risk_level, _policy = active.fixed_risk
            base_score, duration_bonus = risk_score, 0
        bbox = observation.bbox
        foot_point = observation.foot_point
        applicable_groups = (
            observation.zone.groups_forbidden
            if event_type == "restricted"
            else observation.zone.groups_watched
        )
        ended_at = self._iso_timestamp(occurred_at) if lifecycle == "end" else None
        attributes: dict[str, Any] = {
            "roi_name": observation.zone.name,
            "semantic_class": observation.semantic_class,
            "applicable_groups": sorted(applicable_groups),
            "occurred_at": self._iso_timestamp(occurred_at),
            "source_timestamp": occurred_at,
        }
        if active.config_snapshot_sha256 is not None:
            attributes["config_snapshot_sha256"] = active.config_snapshot_sha256
        if lifecycle == "end":
            attributes["end_reason"] = end_reason
        if active.fixed_risk is not None:
            attributes["risk_policy"] = dict(active.fixed_risk[2])
        payload = {
            "schema_version": "1.0.0",
            "event_id": active.event_id,
            "lifecycle": lifecycle,
            "event_type": event_type,
            "camera_id": camera_id,
            "roi_id": roi_id,
            "canonical_track_id": canonical_track_id,
            "dedup_key": ":".join(key),
            "object": {
                "class_id": observation.class_id,
                "class_name": observation.class_name,
                "group": observation.group,
                "confidence": observation.confidence,
                "bbox": {"x1": bbox[0], "y1": bbox[1], "x2": bbox[2], "y2": bbox[3]},
                "foot_point": {"x": foot_point[0], "y": foot_point[1]},
            },
            "timestamps": {
                "started_at": self._iso_timestamp(active.started_at),
                "last_observed_at": self._iso_timestamp(active.last_observed_at),
                "ended_at": ended_at,
            },
            "risk": {
                "score": risk_score,
                "level": risk_level,
                "factors": {
                    "base": base_score,
                    "duration_bonus": duration_bonus,
                },
            },
            "media": {"snapshot_path": None, "clip_path": None},
            "attributes": attributes,
        }
        return EventTransition(payload)

    def reset(self) -> None:
        self._last_frame_at.clear()
        self._presence_started_at.clear()
        self._candidates.clear()
        self._active.clear()
        self._cooldown_until.clear()
