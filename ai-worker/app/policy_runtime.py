"""Selective detection policy resolution, mailbox, geometry adapter and worker ACK."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import inspect
import json
from math import isfinite
from pathlib import Path
from threading import Lock
from typing import Any

from app.config.behavior_config import (
    camera_behavior_config,
    gathering_settings,
    presence_settings,
    roi_near_moto_settings,
)
from app.config.events_config import load_events_config
from app.geometry.geometry import Point, point_in_polygon
from app.runtime_config import camera_configuration, merge_config, validate_scope_override

WORKER_STATUS_PREFIX = "camera-rule-status-v1"
DEFAULT_DETECTION_STATUS = {"publish_interval_seconds": 3.0, "ttl_seconds": 30.0}
REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True, slots=True)
class GeometryZone:
    """Geometry-only zone view for near-moto ROIs, including behavior_only system ROIs."""

    zone_id: str
    polygon: tuple[Point, ...]
    enabled: bool = True

    def contains_point(self, point: Point) -> bool:
        return self.enabled and point_in_polygon(point, self.polygon)


class PolicyMailbox:
    """Thread-safe mailbox tracking pending hot updates and latest policy snapshot."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._pending: tuple[dict[str, Any], list[dict[str, Any]]] | None = None
        self._latest: tuple[dict[str, Any], list[dict[str, Any]]] | None = None

    def put(self, camera: dict[str, Any], overrides: list[dict[str, Any]]) -> None:
        snapshot = (deepcopy(camera), deepcopy(overrides))
        with self._lock:
            self._latest = snapshot
            self._pending = snapshot

    def take(self) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
        with self._lock:
            item = self._pending
            self._pending = None
            if item is None:
                return None
            return deepcopy(item[0]), deepcopy(item[1])

    def checkout_latest(
        self,
        default_camera: dict[str, Any],
        default_overrides: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Return latest mailbox snapshot on session restart without retaining stale pending delta."""
        with self._lock:
            self._pending = None
            if self._latest is None:
                return deepcopy(default_camera), deepcopy(default_overrides)
            return deepcopy(self._latest[0]), deepcopy(self._latest[1])


@dataclass(frozen=True, slots=True)
class ResolvedCameraPolicy:
    policy_checksum: str
    status_publish_interval_seconds: float
    status_ttl_seconds: float
    security_rois: tuple[dict[str, Any], ...]
    roi_events_data: dict[str, dict[str, Any]]
    near_moto_rois: dict[str, tuple[dict[str, Any], Any]]
    presence_settings: Any | None
    gathering_settings: Any | None
    behavior_data: dict[str, Any] | None
    ai_data: dict[str, Any]
    events_data: dict[str, Any]
    legacy_overrides: tuple[dict[str, Any], ...]


def load_detection_status_settings(root: Path, overrides: list[dict[str, Any]]) -> tuple[float, float]:
    candidate = root / "config" / "detection.yaml"
    if not candidate.exists():
        candidate = REPO_ROOT / "config" / "detection.yaml"
    data = json.loads(candidate.read_text(encoding="utf-8")) if candidate.exists() else {"status": dict(DEFAULT_DETECTION_STATUS)}
    status = dict(data.get("status", DEFAULT_DETECTION_STATUS))
    for item in overrides:
        if item.get("scope") == "global" and item.get("scope_public_id") is None:
            det = item.get("config", {}).get("detection")
            if isinstance(det, dict) and isinstance(det.get("status"), dict):
                status = merge_config(status, det["status"])
    interval = float(status["publish_interval_seconds"])
    ttl = float(status["ttl_seconds"])
    if not isfinite(interval) or not isfinite(ttl) or interval <= 0 or ttl <= 0 or interval >= ttl:
        raise ValueError("Invalid detection status interval or TTL")
    return interval, ttl


def strip_policy_only_fields(camera: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in camera.items() if k != "rois"}


def _behavior_session_part(behavior_cfg: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(behavior_cfg, dict):
        return None
    kept: dict[str, Any] = {}
    for key in ("tracking", "timing", "evidence", "levels_by_kind", "history_update_seconds"):
        if key in behavior_cfg:
            kept[key] = behavior_cfg[key]
    for key, threshold_keys in (
        ("presence", ("classes", "threshold_seconds")),
        ("gathering", ("threshold_seconds", "max_group_span_ratio", "max_motion_ratio", "motion_window_seconds")),
    ):
        section = behavior_cfg.get(key)
        if isinstance(section, dict):
            sub = {k: section[k] for k in threshold_keys if k in section}
            if sub:
                kept[key] = sub
    return kept or None


def session_fingerprint(camera: dict[str, Any], overrides: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Extract only source/model/tracker/pipeline settings requiring a camera session restart."""
    camera_part = strip_policy_only_fields(camera)
    session_overrides: list[dict[str, Any]] = []
    for item in overrides:
        if item.get("scope") == "roi":
            continue
        cfg = item.get("config", {})
        kept = {k: v for k, v in cfg.items() if k not in ("behaviors", "detection")}
        beh = _behavior_session_part(cfg.get("behaviors"))
        if beh is not None:
            kept["behaviors"] = beh
        if kept:
            session_overrides.append({
                "scope": item["scope"],
                "scope_public_id": item.get("scope_public_id"),
                "config": kept,
            })
    return camera_part, session_overrides


def _camera_detection_override(camera_id: str, overrides: list[dict[str, Any]]) -> dict[str, Any]:
    for item in overrides:
        if item.get("scope") == "camera" and item.get("scope_public_id") == camera_id:
            det = item.get("config", {}).get("detection")
            if isinstance(det, dict):
                return det
    return {}


def _select_rule_rois(
    rois: list[dict[str, Any]],
    rule_key: str,
    rule_override: dict[str, Any] | None,
) -> tuple[bool, list[dict[str, Any]]]:
    if rule_override is None:
        return True, [
            roi for roi in rois
            if roi.get("enabled", True)
            and roi.get("system_rule") is None
            and roi.get("rule_type") == rule_key
        ]

    enabled = bool(rule_override.get("enabled", True)) if rule_key != "loitering" else True
    if not enabled:
        return False, []

    mode = rule_override.get("mode", "selected_rois")
    if mode == "full_frame":
        return True, [
            roi for roi in rois
            if roi.get("enabled", True) and roi.get("system_rule") == rule_key
        ]
    if mode == "selected_rois":
        wanted = set(rule_override.get("roi_ids", []))
        return True, [
            roi for roi in rois
            if roi.get("enabled", True)
            and roi.get("system_rule") is None
            and roi.get("rule_type") == rule_key
            and roi.get("public_id") in wanted
        ]
    raise ValueError(f"Unsupported detection mode for {rule_key}: {mode}")


def resolve_camera_policy(
    root: Path,
    camera: dict[str, Any],
    overrides: list[dict[str, Any]],
    *,
    enable_behavior_tracking: bool,
    tmp_dir: Path | None = None,
) -> ResolvedCameraPolicy:
    """Resolve and validate the complete active rule policy before mutating running engines."""
    config_dir = root / "config"
    ai_base = json.loads((config_dir / "ai.yaml").read_text(encoding="utf-8"))
    events_base = json.loads((config_dir / "events.yaml").read_text(encoding="utf-8"))
    camera_id = camera["public_id"]

    publish_interval, ttl_seconds = load_detection_status_settings(root, overrides)
    legacy_overrides = [
        {**item, "config": {k: v for k, v in item["config"].items() if k not in ("behaviors", "detection")}}
        for item in overrides
    ]
    ai_data, events_data = camera_configuration(ai_base, events_base, camera_id, legacy_overrides)

    behavior_data = presence = gathering = None
    if enable_behavior_tracking:
        behavior_data = camera_behavior_config(config_dir / "behaviors.yaml", camera_id, overrides)
        presence = presence_settings(behavior_data)
        gathering = gathering_settings(behavior_data)

    det_override = _camera_detection_override(camera_id, overrides)
    rois = list(camera.get("rois", []))

    security_rois: list[dict[str, Any]] = []
    roi_events_data: dict[str, dict[str, Any]] = {}
    for rule_key in ("intrusion", "restricted", "loitering"):
        rule_cfg = det_override.get(rule_key)
        if rule_key == "loitering" and behavior_data is not None:
            if not behavior_data.get("roi_loitering", {"enabled": True})["enabled"]:
                continue
        enabled, chosen = _select_rule_rois(rois, rule_key, rule_cfg)
        if not enabled:
            continue
        for roi in chosen:
            if roi.get("rule_type") == "behavior_only":
                continue
            roi_data = deepcopy(events_data)
            for override in legacy_overrides:
                if override["scope"] == "roi" and override["scope_public_id"] == roi["public_id"]:
                    validate_scope_override(events_data, override)
                    roi_data = merge_config(roi_data, override["config"])
            if tmp_dir is not None:
                tmp_file = tmp_dir / f"validate-roi-{roi['public_id']}.json"
                tmp_file.write_text(json.dumps(roi_data), encoding="utf-8")
                load_events_config(tmp_file)
            security_rois.append(roi)
            roi_events_data[roi["public_id"]] = roi_data

    near_moto_rois: dict[str, tuple[dict[str, Any], Any]] = {}
    if behavior_data is not None:
        near_override = det_override.get("person_near_moto")
        if near_override is None:
            for roi in rois:
                if not roi.get("enabled", True) or roi.get("system_rule") is not None:
                    continue
                settings = roi_near_moto_settings(behavior_data, roi["public_id"], overrides)
                if settings is not None and settings.enabled:
                    near_moto_rois[roi["public_id"]] = (roi, settings)
        else:
            master_enabled = bool(near_override.get("enabled", True))
            if master_enabled:
                mode = near_override.get("mode", "selected_rois")
                if mode == "full_frame":
                    candidates = [
                        roi for roi in rois
                        if roi.get("enabled", True) and roi.get("system_rule") == "person_near_moto"
                    ]
                elif mode == "selected_rois":
                    wanted = set(near_override.get("roi_ids", []))
                    candidates = [
                        roi for roi in rois
                        if roi.get("enabled", True)
                        and roi.get("system_rule") is None
                        and roi.get("public_id") in wanted
                    ]
                else:
                    raise ValueError(f"Unsupported detection mode for person_near_moto: {mode}")
                for roi in candidates:
                    settings = roi_near_moto_settings(behavior_data, roi["public_id"], overrides)
                    if settings is not None and settings.enabled:
                        near_moto_rois[roi["public_id"]] = (roi, settings)

    # Canonical checksum representing effective rules & scopes (excludes UI prefs and ACK timing).
    canonical_policy = {
        "security": [
            {
                "roi_id": roi["public_id"],
                "rule_type": roi["rule_type"],
                "polygon": roi["polygon"],
                "coordinate_space": roi["coordinate_space"],
                "groups_watched": roi["groups_watched"],
                "groups_forbidden": roi["groups_forbidden"],
                "rule_parameters": roi["rule_parameters"],
                "events": roi_events_data[roi["public_id"]],
            }
            for roi in sorted(security_rois, key=lambda item: item["public_id"])
        ],
        "behaviors": {
            "presence": {
                "enabled": bool(presence and presence.enabled),
                "threshold_seconds": presence.threshold_seconds if presence else None,
            } if behavior_data is not None else None,
            "gathering": {
                "enabled": bool(gathering and gathering.enabled),
                "threshold_seconds": gathering.threshold_seconds if gathering else None,
            } if behavior_data is not None else None,
            "near_moto": [
                {
                    "roi_id": roi_id,
                    "polygon": roi["polygon"],
                    "coordinate_space": roi["coordinate_space"],
                    "always_on": settings.always_on,
                    "schedules": [
                        {"days": list(w.days), "start": w.start_minute, "end": w.end_minute}
                        for w in settings.schedules
                    ],
                    "distance_ratio": settings.distance_ratio,
                    "confirm_seconds": settings.confirm_seconds,
                    "parked_seconds": settings.parked_seconds,
                    "max_motion_ratio": settings.max_motion_ratio,
                }
                for roi_id, (roi, settings) in sorted(near_moto_rois.items())
            ] if behavior_data is not None else None,
        },
    }
    policy_checksum = hashlib.sha256(
        json.dumps(canonical_policy, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    return ResolvedCameraPolicy(
        policy_checksum=policy_checksum,
        status_publish_interval_seconds=publish_interval,
        status_ttl_seconds=ttl_seconds,
        security_rois=tuple(security_rois),
        roi_events_data=roi_events_data,
        near_moto_rois=near_moto_rois,
        presence_settings=presence,
        gathering_settings=gathering,
        behavior_data=behavior_data,
        ai_data=ai_data,
        events_data=events_data,
        legacy_overrides=tuple(legacy_overrides),
    )


def scale_geometry_zone(roi: dict[str, Any], width: int, height: int) -> GeometryZone:
    space = roi["coordinate_space"]
    scale_x = width if space["mode"] == "normalized" else width / space["width"]
    scale_y = height if space["mode"] == "normalized" else height / space["height"]
    return GeometryZone(
        zone_id=roi["public_id"],
        polygon=tuple((x * scale_x, y * scale_y) for x, y in roi["polygon"]),
        enabled=bool(roi.get("enabled", True)),
    )


def redis_supports_ttl(redis: Any) -> bool:
    setter = getattr(redis, "set", None)
    if setter is None:
        return False
    try:
        sig = inspect.signature(setter)
    except (TypeError, ValueError):
        return False
    return "ex" in sig.parameters or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())


def publish_worker_status(
    redis: Any,
    *,
    camera_id: str,
    session_id: str,
    applied_policy_checksum: str,
    applied_at: datetime,
    frame_sequence: int,
    heartbeat_at: datetime,
    ttl_seconds: float,
    status: str = "applied",
    error_code: str | None = None,
) -> None:
    if not redis_supports_ttl(redis):
        return
    payload = json.dumps(
        {
            "schema_version": "1.0.0",
            "camera_id": camera_id,
            "camera_session_id": session_id,
            "applied_policy_checksum": applied_policy_checksum,
            "applied_at": applied_at.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "frame_sequence": frame_sequence,
            "heartbeat_at": heartbeat_at.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "status": status,
            "error_code": error_code,
        },
        separators=(",", ":"),
    )
    redis.set(f"{WORKER_STATUS_PREFIX}:{camera_id}", payload, ex=max(1, int(round(ttl_seconds))))

