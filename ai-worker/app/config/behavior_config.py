"""Resolve the behavior pilot settings from defaults and camera overrides."""

import json
from math import isfinite
from pathlib import Path
import re

from app.events.gathering import GatheringSettings
from app.events.long_presence import PresenceSettings
from app.events.person_near_moto import NearMotoSettings, ScheduleWindow
from app.runtime_config import merge_config


def _positive_number(value) -> bool:
    return type(value) in (int, float) and isfinite(value) and value > 0


def _tracking(data: dict) -> dict[str, float]:
    tracking = data.get("tracking")
    if not isinstance(tracking, dict) or set(tracking) != {"recovery_seconds", "recovery_distance_ratio"}:
        raise ValueError("Behavior tracking requires recovery_seconds and recovery_distance_ratio")
    seconds = tracking["recovery_seconds"]
    ratio = tracking["recovery_distance_ratio"]
    if not _positive_number(seconds):
        raise ValueError("recovery_seconds must be finite and positive")
    if type(ratio) not in (int, float) or not 0 < ratio <= 1:
        raise ValueError("recovery_distance_ratio must be in (0, 1]")
    return {"recovery_seconds": float(seconds), "recovery_distance_ratio": float(ratio)}


def _read(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") not in ("1.0.0", "1.1.0", "1.2.0", "1.3.0", "1.4.0", "1.5.0"):
        raise ValueError("Unsupported behavior configuration version")
    return data


def load_behavior_tracking(path: Path) -> dict[str, float]:
    return _tracking(_read(path))


def camera_behavior_config(path: Path, camera_id: str, overrides: list[dict]) -> dict:
    data = _read(path)
    for scope, target in (("global", None), ("camera", camera_id)):
        for override in overrides:
            if (override["scope"], override["scope_public_id"]) != (scope, target):
                continue
            fragment = override["config"].get("behaviors")
            if fragment is None:
                continue
            if not isinstance(fragment, dict) or "schema_version" in fragment:
                raise ValueError("Invalid behavior override")
            presence = fragment.get("presence", {})
            if not isinstance(presence, dict):
                raise ValueError("Invalid presence override")
            if scope == "camera" and "classes" in presence:
                raise ValueError("Behavior presence classes are configured globally")
            if scope == "camera" and "near_moto" in fragment:
                raise ValueError("Near-moto settings are configured globally or by ROI")
            data = merge_config(data, fragment)
    data["tracking"] = _tracking(data)
    return data


def presence_settings(data: dict) -> PresenceSettings | None:
    if data["schema_version"] == "1.0.0":
        return None
    presence, timing = data.get("presence"), data.get("timing")
    roi_loitering = data.get("roi_loitering")
    if (not isinstance(presence, dict) or not isinstance(roi_loitering, dict)
        or type(presence.get("enabled")) is not bool or type(roi_loitering.get("enabled")) is not bool
        or presence.get("classes") != ["person"] or not _positive_number(presence.get("threshold_seconds"))):
        raise ValueError("Invalid long-presence settings")
    gap = timing.get("max_observation_gap_seconds") if isinstance(timing, dict) else None
    grace = timing.get("missing_grace_seconds") if isinstance(timing, dict) else None
    if not _positive_number(gap) or not _positive_number(grace) or gap > grace:
        raise ValueError("Invalid presence gap or grace period")
    return PresenceSettings(presence["enabled"], tuple(presence["classes"]), presence["threshold_seconds"], gap, grace)


def gathering_settings(data: dict) -> GatheringSettings | None:
    if data["schema_version"] not in ("1.3.0", "1.4.0", "1.5.0"):
        return None
    configured = data.get("gathering")
    if not isinstance(configured, dict) or type(configured.get("enabled")) is not bool:
        raise ValueError("Invalid gathering switch")
    for key in ("threshold_seconds", "max_group_span_ratio", "max_motion_ratio", "motion_window_seconds"):
        if not _positive_number(configured.get(key)) or (key.endswith("_ratio") and configured[key] > 1):
            raise ValueError(f"Invalid gathering.{key}")
    timing = data["timing"]
    return GatheringSettings(configured["enabled"], configured["threshold_seconds"], configured["max_group_span_ratio"],
                             configured["max_motion_ratio"], configured["motion_window_seconds"],
                             timing["max_observation_gap_seconds"], timing["missing_grace_seconds"])


def _minute(value) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError("Schedule times must be in HH:MM format")
    hour, minute = map(int, value.split(":"))
    return hour * 60 + minute


def _schedule(window) -> ScheduleWindow:
    if not isinstance(window, dict) or set(window) != {"days", "start", "end"}:
        raise ValueError("A schedule needs days, start and end")
    days = window["days"]
    if (not isinstance(days, list) or not days or any(type(day) is not int or not 1 <= day <= 7 for day in days)
        or len(set(days)) != len(days)):
        raise ValueError("Schedule days must be unique integers from 1 to 7")
    start, end = _minute(window["start"]), _minute(window["end"])
    if start == end:
        raise ValueError("Schedule start and end must differ")
    return ScheduleWindow(tuple(sorted(days)), start, end)


def roi_near_moto_settings(data: dict, roi_id: str, overrides: list[dict]) -> NearMotoSettings | None:
    if data["schema_version"] in ("1.0.0", "1.1.0"):
        return None
    near = data.get("near_moto")
    if not isinstance(near, dict):
        raise ValueError("Near-moto defaults must be an object")
    # An ROI must explicitly opt in so existing monitoring zones are not treated as parking zones.
    selected = False
    for override in overrides:
        if (override["scope"], override["scope_public_id"]) != ("roi", roi_id):
            continue
        fragment = override["config"].get("behaviors", {})
        if not isinstance(fragment, dict) or set(fragment) - {"near_moto"}:
            raise ValueError("Behavior ROI overrides only support near_moto")
        if "near_moto" not in fragment:
            continue
        if not isinstance(fragment["near_moto"], dict):
            raise ValueError("Near-moto overrides must be an object")
        near = merge_config(near, fragment["near_moto"])
        selected |= fragment["near_moto"].get("enabled") is True
    always_on = near.get("always_on", False)
    if type(near.get("enabled")) is not bool or type(always_on) is not bool or not isinstance(near.get("schedules"), list):
        raise ValueError("Invalid near-moto switch or schedule")
    schedules = tuple(_schedule(window) for window in near["schedules"])
    for key in ("distance_ratio", "max_motion_ratio", "confirm_seconds", "parked_seconds"):
        if not _positive_number(near.get(key)) or (key.endswith("_ratio") and near[key] > 1):
            raise ValueError(f"Invalid near_moto.{key}")
    enabled = near["enabled"] and selected
    if enabled and not always_on and not schedules:
        raise ValueError("An enabled near-moto ROI requires at least one schedule")
    timing = data["timing"]
    return NearMotoSettings(enabled, schedules, near["distance_ratio"], near["confirm_seconds"],
                            near["parked_seconds"], near["max_motion_ratio"],
                            timing["max_observation_gap_seconds"], timing["missing_grace_seconds"],
                            always_on=always_on)
