"""Typed loader for the versioned security-event configuration."""

from __future__ import annotations

import json
import hashlib
import math
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from typing import Literal
from functools import lru_cache

EventType = Literal["intrusion", "restricted", "loitering"]
RiskLevelName = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


@lru_cache
def manual_contract() -> dict:
    path = Path(__file__).resolve().parents[3] / "docs/contracts/events-config-schema-v2.json"
    return json.loads(path.read_text("utf8"))["properties"]["risk"]["properties"]


@dataclass(frozen=True, slots=True)
class WatchedRuleConfig:
    default_groups_watched: frozenset[str]


@dataclass(frozen=True, slots=True)
class RestrictedRuleConfig:
    default_groups_forbidden: frozenset[str]


@dataclass(frozen=True, slots=True)
class LoiteringRuleConfig:
    default_groups_watched: frozenset[str]
    duration_seconds: float
    movement_allowed: bool


@dataclass(frozen=True, slots=True)
class RulesConfig:
    intrusion: WatchedRuleConfig
    restricted: RestrictedRuleConfig
    loitering: LoiteringRuleConfig


@dataclass(frozen=True, slots=True)
class TimingConfig:
    debounce_seconds: float
    end_grace_seconds: float
    cooldown_seconds: float
    update_interval_seconds: float
    cooldown_scope: str = "canonical_track"


@dataclass(frozen=True, slots=True)
class DurationBonusConfig:
    after_seconds: float
    points: int


@dataclass(frozen=True, slots=True)
class RiskLevelConfig:
    name: RiskLevelName
    minimum: int
    maximum: int


@dataclass(frozen=True, slots=True)
class RiskConfig:
    base_scores: dict[EventType, int]
    duration_bonus: DurationBonusConfig
    levels: tuple[RiskLevelConfig, ...]
    mode: str = "formula"
    levels_by_event_type: dict[EventType, RiskLevelName] = field(default_factory=dict)
    compatibility_scores: dict[RiskLevelName, int] = field(default_factory=dict)

    def level_for(self, score: int) -> RiskLevelName:
        for level in self.levels:
            if level.minimum <= score <= level.maximum:
                return level.name
        raise ValueError(f"risk score is outside configured levels: {score}")


@dataclass(frozen=True, slots=True)
class MediaConfig:
    snapshot_enabled: bool
    clip_enabled: bool
    pre_event_seconds: float
    post_event_seconds: float
    relative_root: PurePath
    full_snapshot_enabled: bool = True


@dataclass(frozen=True, slots=True)
class EventsConfig:
    schema_version: str
    object_groups: dict[str, tuple[str, ...]]
    rules: RulesConfig
    timing: TimingConfig
    dedup_fields: tuple[str, ...]
    risk: RiskConfig
    media: MediaConfig
    checksum: str = ""
    grouping: dict[str, float] = field(default_factory=dict)


def _non_negative(name: str, value: float) -> None:
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} cannot be negative")


def load_events_config(path: str | Path) -> EventsConfig:
    config_path = Path(path)
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise FileNotFoundError(f"events config not found: {config_path}") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"events config is not JSON-compatible YAML: {config_path}") from error

    if data.get("schema_version") not in ("1.0.0", "2.0.0", "3.0.0"):
        raise ValueError("unsupported events config schema_version")

    rules_data = data["rules"]
    timing_data = data["timing"]
    risk_data = data["risk"]
    media_data = data["media"]
    timing = TimingConfig(**timing_data)
    for name, value in timing_data.items():
        if name != "cooldown_scope":
            _non_negative(name, float(value))
    if timing.update_interval_seconds <= 0:
        raise ValueError("update_interval_seconds must be positive")

    loitering_data = rules_data["loitering"]
    loitering_duration = float(loitering_data["duration_seconds"])
    if loitering_duration <= 0:
        raise ValueError("loitering duration_seconds must be positive")
    rules = RulesConfig(
        intrusion=WatchedRuleConfig(
            frozenset(rules_data["intrusion"]["default_groups_watched"]),
        ),
        restricted=RestrictedRuleConfig(
            frozenset(rules_data["restricted"]["default_groups_forbidden"]),
        ),
        loitering=LoiteringRuleConfig(
            default_groups_watched=frozenset(loitering_data["default_groups_watched"]),
            duration_seconds=loitering_duration,
            movement_allowed=bool(loitering_data["movement_allowed"]),
        ),
    )

    levels = tuple(RiskLevelConfig(**level) for level in risk_data["levels"])
    sorted_levels = tuple(sorted(levels, key=lambda level: level.minimum))
    if not sorted_levels or sorted_levels[0].minimum != 0 or sorted_levels[-1].maximum != 100:
        raise ValueError("risk levels must cover 0..100")
    for previous, current in zip(sorted_levels, sorted_levels[1:]):
        if current.minimum != previous.maximum + 1:
            raise ValueError("risk levels must be contiguous and non-overlapping")
    manual = data["schema_version"] in ("2.0.0", "3.0.0")
    if manual:
        expected_scope = ("camera_session_roi_event_type_track" if data["schema_version"] == "3.0.0"
                          else "camera_roi_event_type")
        if risk_data.get("mode") != "manual_per_type" or timing.cooldown_scope != expected_scope:
            raise ValueError(f"{data['schema_version']} requires manual_per_type and {expected_scope} cooldown")
        selected_levels = dict(risk_data["levels_by_event_type"])
        compatibility = dict(risk_data["compatibility_scores"])
        if set(selected_levels) != {"intrusion", "restricted", "loitering"} or set(compatibility) != {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
            raise ValueError("manual policy must define all event types and levels")
        if any(level not in compatibility for level in selected_levels.values()):
            raise ValueError("invalid selected risk level")
        base_scores = {event: compatibility[level] for event, level in selected_levels.items()}
        duration_bonus = DurationBonusConfig(0, 0)
    else:
        selected_levels, compatibility = {}, {}
        base_scores = dict(risk_data["base_scores"])
        duration_bonus = DurationBonusConfig(**risk_data["duration_bonus"])
    if set(base_scores) != {"intrusion", "restricted", "loitering"}:
        raise ValueError("risk base_scores must define every event type")
    if any(not 0 <= score <= 100 for score in base_scores.values()):
        raise ValueError("risk base scores must be in 0..100")
    _non_negative("duration_bonus.after_seconds", duration_bonus.after_seconds)
    if not 0 <= duration_bonus.points <= 100:
        raise ValueError("duration bonus points must be in 0..100")
    risk = RiskConfig(base_scores, duration_bonus, sorted_levels,
                      "manual_per_type" if manual else "formula", selected_levels, compatibility)
    if manual:
        for name, score in compatibility.items():
            if type(score) is not int or not 0 <= score <= 100 or risk.level_for(score) != name:
                raise ValueError("compatibility score must match its risk level")
        contract = manual_contract()
        expected_scores = {name: rule["const"] for name, rule in contract["compatibility_scores"]["properties"].items()}
        normalized_levels = [{"name":level.name,"minimum":level.minimum,"maximum":level.maximum} for level in sorted_levels]
        if compatibility != expected_scores or normalized_levels != contract["levels"]["const"]:
            raise ValueError("v2 technical score/level boundaries differ from the approved contract")
        grouping = dict(data["grouping"])
        if set(grouping) != {"window_seconds", "active_freshness_seconds"} or any(type(value) is not int or value <= 0 for value in grouping.values()):
            raise ValueError("grouping requires positive window and freshness")
    else:
        grouping = {}

    relative_root = PurePath(media_data["relative_root"])
    if relative_root.is_absolute() or relative_root.anchor:
        raise ValueError("media relative_root must be relative")
    media = MediaConfig(
        snapshot_enabled=bool(media_data["snapshot_enabled"]),
        clip_enabled=bool(media_data["clip_enabled"]),
        pre_event_seconds=float(media_data["pre_event_seconds"]),
        post_event_seconds=float(media_data["post_event_seconds"]),
        relative_root=relative_root,
        full_snapshot_enabled=bool(media_data.get("full_snapshot_enabled", True)),
    )
    _non_negative("pre_event_seconds", media.pre_event_seconds)
    _non_negative("post_event_seconds", media.post_event_seconds)

    dedup_fields = tuple(data["dedup"]["fields"])
    expected_dedup = ("camera_id", "roi_id", "event_type", "canonical_track_id")
    if dedup_fields != expected_dedup:
        raise ValueError("dedup fields/order differ from contract")

    object_groups = {
        group: tuple(class_names)
        for group, class_names in data["object_groups"].items()
    }
    return EventsConfig(
        schema_version=data["schema_version"],
        object_groups=object_groups,
        rules=rules,
        timing=timing,
        dedup_fields=dedup_fields,
        risk=risk,
        media=media,
        checksum=hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",", ":")).encode("utf8")).hexdigest(),
        grouping=grouping,
    )
