"""Camera detection settings read/write service, context CAS and worker ACK lookup."""
from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta, timezone
import hashlib
import json
import re
from typing import Any, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from redis.exceptions import RedisError
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from fa26ai42_backend.api.cameras import get_camera_or_404
from fa26ai42_backend.behavior_configuration import (
    active_behavior_overrides,
    effective_behaviors,
    validate_behavior_targets,
    validate_scope,
)
from fa26ai42_backend.configuration import (
    config_checksum,
    defaults,
    effective_config,
    merge,
    validate_active_scopes,
)
from fa26ai42_backend.detection_configuration import (
    SYSTEM_ROI_NAME_PREFIX,
    status_settings,
    validate_detection_fragment,
)
from fa26ai42_backend.models import Camera, ConfigRevision, Roi, User

VIETNAM_TZ = timezone(timedelta(hours=7), "Asia/Saigon")
WORKER_STATUS_PREFIX = "camera-rule-status-v1"
SCHEDULE_TIME_RE = re.compile(r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
FULL_FRAME_POLYGON = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
FULL_FRAME_SPACE = {"width": 1, "height": 1, "mode": "normalized"}

ObjectGroup = Literal["people", "two_wheelers", "four_wheelers"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NearMotoScheduleInput(StrictModel):
    days: list[int] = Field(min_length=1, max_length=7)
    start: str
    end: str

    @model_validator(mode="after")
    def validate_slot(self) -> "NearMotoScheduleInput":
        if any(day < 1 or day > 7 for day in self.days) or len(set(self.days)) != len(self.days):
            raise ValueError("Ngày trong lịch phải nằm trong 1..7 và không trùng lặp")
        if not SCHEDULE_TIME_RE.match(self.start) or not SCHEDULE_TIME_RE.match(self.end) or self.start == self.end:
            raise ValueError("Giờ bắt đầu/kết thúc phải có dạng HH:MM và khác nhau")
        return self


class NearMotoFullFrameInput(StrictModel):
    enabled: bool | None = None
    always_on: bool | None = None
    schedules: list[NearMotoScheduleInput] | None = Field(default=None, max_length=24)
    distance_ratio: float | None = Field(default=None, gt=0, le=1, allow_inf_nan=False)
    confirm_seconds: float | None = Field(default=None, gt=0, le=86400, allow_inf_nan=False)
    parked_seconds: float | None = Field(default=None, gt=0, le=86400, allow_inf_nan=False)
    max_motion_ratio: float | None = Field(default=None, gt=0, le=1, allow_inf_nan=False)

    @field_validator("distance_ratio", "confirm_seconds", "parked_seconds", "max_motion_ratio", mode="before")
    @classmethod
    def _reject_boolean_numbers(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("Giá trị số không được là kiểu boolean")
        return value


class FullFrameParametersInput(StrictModel):
    groups_watched: list[ObjectGroup] | None = None
    groups_forbidden: list[ObjectGroup] | None = None
    dwell_seconds: float | None = Field(default=None, gt=0, le=86400)
    near_moto: NearMotoFullFrameInput | None = None


class RoiRulePatchInput(StrictModel):
    enabled: bool | None = None
    mode: Literal["full_frame", "selected_rois"] | None = None
    roi_ids: list[UUID] | None = Field(default=None, max_length=200)
    full_frame_parameters: FullFrameParametersInput | None = None
    roi_near_moto_overrides: dict[UUID, NearMotoFullFrameInput] | None = Field(default=None, max_length=200)


class CameraRulePatchInput(StrictModel):
    enabled: bool | None = None
    threshold_seconds: float | None = Field(default=None, gt=0, le=86400, allow_inf_nan=False)

    @field_validator("threshold_seconds", mode="before")
    @classmethod
    def _reject_boolean_threshold(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("threshold_seconds must be a finite number")
        return value


CameraRuleToggleInput = CameraRulePatchInput


class DetectionRulesPatchInput(StrictModel):
    intrusion: RoiRulePatchInput | None = None
    restricted: RoiRulePatchInput | None = None
    loitering: RoiRulePatchInput | None = None
    person_near_moto: RoiRulePatchInput | None = None
    long_presence: CameraRulePatchInput | None = None
    gathering: CameraRulePatchInput | None = None


class DetectionSettingsPatchRequest(StrictModel):
    expected_revision: int = Field(ge=0, strict=True)
    expected_context_checksum: str = Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")
    rules: DetectionRulesPatchInput


def _lock_scope(session: Session) -> None:
    key = int.from_bytes(hashlib.sha256(b"config-revisions").digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:key)").bindparams(key=key))


def _strip_custom_roots(config: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in config.items() if k not in ("behaviors", "detection")}


def _in_schedule_now(
    schedules: list[dict[str, Any]],
    now_utc: datetime,
    *,
    always_on: bool = False,
) -> bool:
    if always_on:
        return True
    if not schedules:
        return False
    local = now_utc.astimezone(VIETNAM_TZ)
    minute = local.hour * 60 + local.minute
    day = local.isoweekday()
    prev_day = 7 if day == 1 else day - 1
    for slot in schedules:
        days = slot["days"]
        sh, sm = map(int, slot["start"].split(":"))
        eh, em = map(int, slot["end"].split(":"))
        start_min, end_min = sh * 60 + sm, eh * 60 + em
        if start_min < end_min:
            if day in days and start_min <= minute < end_min:
                return True
        else:
            if (day in days and minute >= start_min) or (prev_day in days and minute < end_min):
                return True
    return False


def _context_checksum(
    global_rev: ConfigRevision | None,
    camera_rev: ConfigRevision | None,
    rois: list[Roi],
    roi_revs: dict[UUID, ConfigRevision],
) -> str:
    payload = {
        "global": [global_rev.revision, global_rev.checksum] if global_rev else [0, ""],
        "camera": [camera_rev.revision, camera_rev.checksum] if camera_rev else [0, ""],
        "rois": [
            {
                "public_id": str(roi.public_id),
                "rule_type": roi.rule_type,
                "system_rule": roi.system_rule,
                "enabled": roi.enabled,
                "revision": roi.revision,
                "groups_watched": roi.groups_watched,
                "groups_forbidden": roi.groups_forbidden,
                "rule_parameters": roi.rule_parameters,
                "config_revision": (
                    [roi_revs[roi.public_id].revision, roi_revs[roi.public_id].checksum]
                    if roi.public_id in roi_revs
                    else [0, ""]
                ),
            }
            for roi in sorted(rois, key=lambda r: str(r.public_id))
        ],
    }
    return config_checksum(payload)


def _effective_roi_near_moto(
    global_behaviors: dict[str, Any],
    roi_behavior_override: dict[str, Any],
) -> dict[str, Any]:
    merged = effective_behaviors([global_behaviors, roi_behavior_override])
    near = merged["near_moto"]
    near["enabled"] = roi_behavior_override.get("near_moto", {}).get("enabled") is True
    return near


def _desired_policy_checksum(
    *,
    effective_events: dict[str, Any],
    effective_beh: dict[str, Any],
    global_beh: dict[str, Any],
    rois: list[Roi],
    roi_configs: dict[UUID, dict[str, Any]],
    resolved_rules: dict[str, dict[str, Any]],
) -> str:
    active_sec_rois: list[Roi] = []
    roi_by_id = {str(r.public_id): r for r in rois}
    for rule_key in ("intrusion", "restricted", "loitering"):
        state = resolved_rules[rule_key]
        if not state["enabled"]:
            continue
        if state["mode"] == "full_frame":
            fid = state["full_frame_roi_id"]
            if fid and fid in roi_by_id and roi_by_id[fid].enabled and roi_by_id[fid].rule_type != "behavior_only":
                active_sec_rois.append(roi_by_id[fid])
        else:
            for rid in state["selected_roi_ids"]:
                roi = roi_by_id.get(rid)
                if roi and roi.enabled and roi.system_rule is None and roi.rule_type == rule_key:
                    active_sec_rois.append(roi)

    _, events_template = defaults()
    event_keys = frozenset(events_template.keys())
    ev_base = {k: v for k, v in effective_events.items() if k in event_keys}
    security_items = []
    for roi in sorted(active_sec_rois, key=lambda r: str(r.public_id)):
        roi_ov = {k: v for k, v in roi_configs.get(roi.public_id, {}).items() if k in event_keys}
        roi_events = merge(ev_base, roi_ov) if roi_ov else ev_base
        security_items.append(
            {
                "roi_id": str(roi.public_id),
                "rule_type": roi.rule_type,
                "polygon": roi.polygon,
                "coordinate_space": roi.coordinate_space,
                "groups_watched": roi.groups_watched,
                "groups_forbidden": roi.groups_forbidden,
                "rule_parameters": roi.rule_parameters,
                "events": roi_events,
            }
        )

    near_state = resolved_rules["person_near_moto"]
    near_candidates: list[Roi] = []
    if near_state["enabled"]:
        if near_state["mode"] == "full_frame":
            fid = near_state["full_frame_roi_id"]
            if fid and fid in roi_by_id and roi_by_id[fid].enabled:
                near_candidates.append(roi_by_id[fid])
        else:
            for rid in near_state["selected_roi_ids"]:
                roi = roi_by_id.get(rid)
                if roi and roi.enabled and roi.system_rule is None:
                    near_candidates.append(roi)

    near_items = []
    for roi in sorted(near_candidates, key=lambda r: str(r.public_id)):
        beh_ov = roi_configs.get(roi.public_id, {}).get("behaviors", {})
        nm = _effective_roi_near_moto(global_beh, beh_ov)
        if not nm["enabled"] or (not nm.get("always_on", False) and not nm["schedules"]):
            continue
        schedules = []
        for slot in nm["schedules"]:
            sh, sm = map(int, slot["start"].split(":"))
            eh, em = map(int, slot["end"].split(":"))
            schedules.append({"days": sorted(slot["days"]), "start": sh * 60 + sm, "end": eh * 60 + em})
        near_items.append(
            {
                "roi_id": str(roi.public_id),
                "polygon": roi.polygon,
                "coordinate_space": roi.coordinate_space,
                "always_on": bool(nm.get("always_on", False)),
                "schedules": schedules,
                "distance_ratio": nm["distance_ratio"],
                "confirm_seconds": nm["confirm_seconds"],
                "parked_seconds": nm["parked_seconds"],
                "max_motion_ratio": nm["max_motion_ratio"],
            }
        )

    canonical_policy = {
        "security": security_items,
        "behaviors": {
            "presence": {
                "enabled": bool(effective_beh["presence"]["enabled"]),
                "threshold_seconds": effective_beh["presence"]["threshold_seconds"],
            },
            "gathering": {
                "enabled": bool(effective_beh["gathering"]["enabled"]),
                "threshold_seconds": effective_beh["gathering"]["threshold_seconds"],
            },
            "near_moto": near_items,
        },
    }
    return config_checksum(canonical_policy)


def _read_worker_status(
    redis: Any,
    *,
    camera_id: UUID,
    desired_policy_checksum: str,
    ttl_seconds: float,
    now_utc: datetime,
) -> dict[str, Any]:
    base = {
        "status": "unknown",
        "applied_policy_checksum": None,
        "desired_policy_checksum": desired_policy_checksum,
        "camera_session_id": None,
        "frame_sequence": None,
        "reported_at": None,
        "error_code": None,
    }
    if redis is None:
        return base
    try:
        raw = redis.get(f"{WORKER_STATUS_PREFIX}:{camera_id}")
    except RedisError:
        return base
    if not raw:
        return base
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return base
    if not isinstance(data, dict):
        return base

    reported_str = data.get("heartbeat_at") or data.get("applied_at")
    stale = True
    if isinstance(reported_str, str):
        try:
            reported_dt = datetime.fromisoformat(reported_str.replace("Z", "+00:00"))
            stale = (now_utc - reported_dt).total_seconds() > ttl_seconds
        except ValueError:
            stale = True

    applied_checksum = data.get("applied_policy_checksum")
    if stale:
        derived_status = "stale"
    elif data.get("status") == "failed":
        derived_status = "failed"
    elif applied_checksum == desired_policy_checksum:
        derived_status = "applied"
    else:
        derived_status = "pending"

    return {
        "status": derived_status,
        "applied_policy_checksum": applied_checksum,
        "desired_policy_checksum": desired_policy_checksum,
        "camera_session_id": data.get("camera_session_id"),
        "frame_sequence": data.get("frame_sequence"),
        "reported_at": reported_str,
        "error_code": data.get("error_code"),
    }


def _load_camera_scope_state(session: Session, camera: Camera) -> dict[str, Any]:
    global_rev = session.scalar(
        select(ConfigRevision).where(ConfigRevision.scope == "global", ConfigRevision.is_active.is_(True))
    )
    camera_rev = session.scalar(
        select(ConfigRevision).where(
            ConfigRevision.scope == "camera",
            ConfigRevision.scope_public_id == camera.public_id,
            ConfigRevision.is_active.is_(True),
        )
    )
    rois = list(
        session.scalars(
            select(Roi).where(Roi.camera_id == camera.id, Roi.deleted_at.is_(None)).order_by(Roi.id)
        )
    )
    roi_uuids = [roi.public_id for roi in rois]
    roi_revs: dict[UUID, ConfigRevision] = {}
    if roi_uuids:
        rows = session.scalars(
            select(ConfigRevision).where(
                ConfigRevision.scope == "roi",
                ConfigRevision.scope_public_id.in_(roi_uuids),
                ConfigRevision.is_active.is_(True),
            )
        )
        roi_revs = {row.scope_public_id: row for row in rows if row.scope_public_id is not None}

    return {
        "global_rev": global_rev,
        "camera_rev": camera_rev,
        "rois": rois,
        "roi_revs": roi_revs,
        "context_checksum": _context_checksum(global_rev, camera_rev, rois, roi_revs),
    }


def _build_detection_response(
    *,
    camera: Camera,
    state: dict[str, Any],
    redis: Any,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    now = now_utc or datetime.now(UTC)
    global_rev: ConfigRevision | None = state["global_rev"]
    camera_rev: ConfigRevision | None = state["camera_rev"]
    rois: list[Roi] = state["rois"]
    roi_revs: dict[UUID, ConfigRevision] = state["roi_revs"]

    global_cfg = global_rev.config if global_rev else {}
    camera_cfg = camera_rev.config if camera_rev else {}
    global_beh = global_cfg.get("behaviors", {})
    camera_beh = camera_cfg.get("behaviors", {})

    effective_ev = effective_config([_strip_custom_roots(global_cfg), _strip_custom_roots(camera_cfg)])
    effective_beh = effective_behaviors([global_beh, camera_beh])
    det_cam = camera_cfg.get("detection", {})

    user_rois = [roi for roi in rois if roi.system_rule is None]
    sys_rois = {roi.system_rule: roi for roi in rois if roi.system_rule is not None}
    roi_configs = {rid: rev.config for rid, rev in roi_revs.items()}

    def roi_summary(roi: Roi) -> dict[str, Any]:
        beh_ov = roi_configs.get(roi.public_id, {}).get("behaviors", {})
        nm = _effective_roi_near_moto(global_beh, beh_ov)
        return {
            "public_id": str(roi.public_id),
            "name": roi.name,
            "rule_type": roi.rule_type,
            "enabled": roi.enabled,
            "groups_watched": roi.groups_watched,
            "groups_forbidden": roi.groups_forbidden,
            "rule_parameters": roi.rule_parameters,
            "near_moto": {
                "enabled": nm["enabled"],
                "always_on": bool(nm.get("always_on", False)),
                "confirm_seconds": float(nm["confirm_seconds"]),
                "schedules": nm["schedules"],
            },
        }

    rules: dict[str, dict[str, Any]] = {}
    user_roi_map = {str(r.public_id): r for r in user_rois}

    for rule_key in ("intrusion", "restricted", "loitering", "person_near_moto"):
        explicit = det_cam.get(rule_key)
        if explicit is None:
            mode = "selected_rois"
            if rule_key == "loitering":
                enabled = bool(effective_beh["roi_loitering"]["enabled"])
            else:
                enabled = True
            if rule_key == "person_near_moto":
                selected_ids = [
                    str(r.public_id)
                    for r in user_rois
                    if r.enabled
                    and roi_configs.get(r.public_id, {}).get("behaviors", {}).get("near_moto", {}).get("enabled") is True
                ]
            else:
                selected_ids = [str(r.public_id) for r in user_rois if r.enabled and r.rule_type == rule_key]
        else:
            mode = explicit.get("mode", "selected_rois")
            enabled = (
                bool(effective_beh["roi_loitering"]["enabled"])
                if rule_key == "loitering"
                else bool(explicit.get("enabled", True))
            )
            selected_ids = [] if mode == "full_frame" else [str(x) for x in explicit.get("roi_ids", [])]

        sys_roi = sys_rois.get(rule_key)
        if rule_key == "intrusion":
            full_params = {
                "groups_watched": (
                    list(sys_roi.groups_watched)
                    if sys_roi is not None
                    else list(effective_ev["rules"]["intrusion"]["default_groups_watched"])
                )
            }
        elif rule_key == "restricted":
            full_params = {
                "groups_forbidden": list(sys_roi.groups_forbidden) if sys_roi is not None else []
            }
        elif rule_key == "loitering":
            full_params = {
                "groups_watched": (
                    list(sys_roi.groups_watched)
                    if sys_roi is not None
                    else list(effective_ev["rules"]["loitering"]["default_groups_watched"])
                ),
                "dwell_seconds": (
                    float(sys_roi.rule_parameters["dwell_seconds"])
                    if sys_roi is not None and "dwell_seconds" in sys_roi.rule_parameters
                    else float(effective_ev["rules"]["loitering"]["duration_seconds"])
                ),
            }
        else:
            if sys_roi is not None:
                sys_beh = roi_configs.get(sys_roi.public_id, {}).get("behaviors", {})
                nm = _effective_roi_near_moto(global_beh, sys_beh)
            else:
                nm = {**effective_beh["near_moto"], "enabled": False, "always_on": False, "schedules": []}
            full_params = {"near_moto": nm}

        available = [
            roi_summary(r)
            for r in user_rois
            if rule_key == "person_near_moto" or r.rule_type == rule_key
        ]

        ready = True
        status_text = "active"
        reason: str | None = None
        reason_code: str | None = None
        if not enabled:
            status_text = "disabled"
        elif mode == "selected_rois":
            if not selected_ids:
                ready = False
                status_text = "unconfigured"
                reason = "Chưa chọn ROI đang bật"
                reason_code = "roi_none_selected"
            else:
                chosen_rois = [user_roi_map.get(rid) for rid in selected_ids]
                if any(r is None or not r.enabled for r in chosen_rois):
                    ready = False
                    status_text = "unconfigured"
                    reason = "ROI đã chọn không còn tồn tại hoặc đang tắt"
                    reason_code = "roi_missing_or_disabled"
                elif rule_key == "restricted" and any(not r.groups_forbidden for r in chosen_rois if r is not None):
                    ready = False
                    status_text = "unconfigured"
                    reason = "ROI vùng cấm chưa có nhóm bị cấm"
                    reason_code = "restricted_roi_missing_groups"
                elif rule_key == "person_near_moto":
                    roi_nms = [
                        _effective_roi_near_moto(
                            global_beh, roi_configs.get(r.public_id, {}).get("behaviors", {})
                        )
                        for r in chosen_rois
                        if r is not None
                    ]
                    if any(
                        not item["enabled"] or (not item.get("always_on", False) and not item["schedules"])
                        for item in roi_nms
                    ):
                        ready = False
                        status_text = "unconfigured"
                        reason = "ROI đã chọn chưa bật gần xe hoặc thiếu lịch"
                        reason_code = "near_moto_roi_unconfigured"
                    elif not any(
                        _in_schedule_now(item["schedules"], now, always_on=bool(item.get("always_on", False)))
                        for item in roi_nms
                    ):
                        status_text = "outside_schedule"
                        reason = "Đang ngoài khung giờ hoạt động"
                        reason_code = "outside_schedule"
        else:
            if rule_key == "restricted" and not full_params["groups_forbidden"]:
                ready = False
                status_text = "unconfigured"
                reason = "Vùng cấm toàn khung chưa chọn nhóm bị cấm"
                reason_code = "restricted_full_frame_missing_groups"
            elif rule_key == "person_near_moto":
                nm = full_params["near_moto"]
                if not nm["enabled"] or (not nm.get("always_on", False) and not nm["schedules"]):
                    ready = False
                    status_text = "unconfigured"
                    reason = "Gần xe toàn khung chưa bật hoặc thiếu lịch hoạt động"
                    reason_code = "near_moto_full_frame_unconfigured"
                elif not _in_schedule_now(nm["schedules"], now, always_on=bool(nm.get("always_on", False))):
                    status_text = "outside_schedule"
                    reason = "Đang ngoài khung giờ hoạt động"
                    reason_code = "outside_schedule"

        rules[rule_key] = {
            "enabled": enabled,
            "mode": mode,
            "selected_roi_ids": selected_ids,
            "full_frame_roi_id": str(sys_roi.public_id) if sys_roi is not None else None,
            "available_rois": available,
            "full_frame_parameters": full_params,
            "ready": ready,
            "status": status_text,
            "reason": reason,
            "reason_code": reason_code,
        }

    rules["long_presence"] = {
        "enabled": bool(effective_beh["presence"]["enabled"]),
        "threshold_seconds": float(effective_beh["presence"]["threshold_seconds"]),
        "ready": True,
        "status": "active" if effective_beh["presence"]["enabled"] else "disabled",
        "reason": None,
        "reason_code": None,
    }
    rules["gathering"] = {
        "enabled": bool(effective_beh["gathering"]["enabled"]),
        "threshold_seconds": float(effective_beh["gathering"]["threshold_seconds"]),
        "ready": True,
        "status": "active" if effective_beh["gathering"]["enabled"] else "disabled",
        "reason": None,
        "reason_code": None,
    }

    desired_checksum = _desired_policy_checksum(
        effective_events=effective_ev,
        effective_beh=effective_beh,
        global_beh=global_beh,
        rois=rois,
        roi_configs=roi_configs,
        resolved_rules=rules,
    )
    ttl = status_settings(global_cfg)["ttl_seconds"]
    worker_status = _read_worker_status(
        redis,
        camera_id=camera.public_id,
        desired_policy_checksum=desired_checksum,
        ttl_seconds=ttl,
        now_utc=now,
    )
    return {
        "camera_id": str(camera.public_id),
        "camera_name": camera.name,
        "current_revision": camera_rev.revision if camera_rev else 0,
        "config_version": camera_rev.config_version if camera_rev else "3.0.0",
        "context_checksum": state["context_checksum"],
        "rules": rules,
        "worker_status": worker_status,
    }


def get_camera_detection_settings(session: Session, camera_id: UUID, redis: Any) -> dict[str, Any]:
    camera = get_camera_or_404(session, camera_id)
    state = _load_camera_scope_state(session, camera)
    return _build_detection_response(camera=camera, state=state, redis=redis)


def _upsert_roi_config_revision(
    session: Session,
    *,
    roi: Roi,
    near_moto_patch: dict[str, Any],
    actor_id: int,
    global_beh: dict[str, Any],
) -> ConfigRevision:
    latest = session.scalar(
        select(ConfigRevision)
        .where(ConfigRevision.scope == "roi", ConfigRevision.scope_public_id == roi.public_id)
        .order_by(ConfigRevision.revision.desc())
        .limit(1)
        .with_for_update()
    )
    previous = copy.deepcopy(latest.config) if latest and latest.is_active else {}
    prev_beh = copy.deepcopy(previous.get("behaviors", {}))
    prev_near = copy.deepcopy(prev_beh.get("near_moto", {}))
    merged_near = {**prev_near, **near_moto_patch}
    new_beh = {**prev_beh, "near_moto": merged_near}
    validate_scope(new_beh, "roi")
    effective_behaviors([global_beh, new_beh])
    new_cfg = {**previous, "behaviors": new_beh}
    session.execute(
        update(ConfigRevision)
        .where(
            ConfigRevision.scope == "roi",
            ConfigRevision.scope_public_id == roi.public_id,
            ConfigRevision.is_active.is_(True),
        )
        .values(is_active=False)
    )
    rev = ConfigRevision(
        scope="roi",
        scope_public_id=roi.public_id,
        revision=1 if latest is None else latest.revision + 1,
        config_version="3.1.0",
        config=new_cfg,
        checksum=config_checksum(new_cfg),
        is_active=True,
        created_by_user_id=actor_id,
    )
    session.add(rev)
    session.flush()
    return rev


def patch_camera_detection_settings(
    session: Session,
    *,
    camera_id: UUID,
    body: DetectionSettingsPatchRequest,
    actor: User,
    redis: Any,
) -> dict[str, Any]:
    _lock_scope(session)
    camera = get_camera_or_404(session, camera_id)
    state = _load_camera_scope_state(session, camera)
    current_rev = state["camera_rev"].revision if state["camera_rev"] else 0
    if body.expected_revision != current_rev or body.expected_context_checksum != state["context_checksum"]:
        raise HTTPException(
            status_code=409,
            detail="Cấu hình camera hoặc danh sách ROI đã thay đổi. Hãy tải lại trước khi lưu.",
        )

    global_cfg = state["global_rev"].config if state["global_rev"] else {}
    global_beh = global_cfg.get("behaviors", {})
    prev_cam_cfg = copy.deepcopy(state["camera_rev"].config) if state["camera_rev"] else {}
    next_cam_cfg = copy.deepcopy(prev_cam_cfg)
    next_beh = copy.deepcopy(next_cam_cfg.get("behaviors", {}))
    next_det = copy.deepcopy(next_cam_cfg.get("detection", {}))

    effective_ev = effective_config([_strip_custom_roots(global_cfg), _strip_custom_roots(prev_cam_cfg)])
    effective_beh = effective_behaviors([global_beh, next_beh])
    rois: list[Roi] = state["rois"]
    user_rois = {roi.public_id: roi for roi in rois if roi.system_rule is None}
    sys_rois = {roi.system_rule: roi for roi in rois if roi.system_rule is not None}
    roi_revs: dict[UUID, ConfigRevision] = state["roi_revs"]

    patch_rules = body.rules
    # 1. Camera-wide behavior switches and threshold overrides
    for rule_key, beh_key in (("long_presence", "presence"), ("gathering", "gathering")):
        rule_patch = getattr(patch_rules, rule_key)
        if rule_patch is not None:
            section = dict(next_beh.get(beh_key, {}))
            if rule_patch.enabled is not None:
                section["enabled"] = rule_patch.enabled
            if rule_patch.threshold_seconds is not None:
                section["threshold_seconds"] = float(rule_patch.threshold_seconds)
            if section:
                next_beh[beh_key] = section

    # 2. ROI-capable rules
    roi_rule_patches = {
        "intrusion": patch_rules.intrusion,
        "restricted": patch_rules.restricted,
        "loitering": patch_rules.loitering,
        "person_near_moto": patch_rules.person_near_moto,
    }
    current_view = _build_detection_response(camera=camera, state=state, redis=None)["rules"]

    for rule_key, rule_patch in roi_rule_patches.items():
        if rule_patch is None:
            continue
        if rule_patch.roi_near_moto_overrides is not None:
            if rule_key != "person_near_moto":
                raise HTTPException(
                    status_code=422,
                    detail=f"Luật {rule_key} không hỗ trợ cấu hình gần xe theo từng ROI",
                )
            for roi_uid, roi_nm_input in rule_patch.roi_near_moto_overrides.items():
                roi_target = user_rois.get(roi_uid)
                if roi_target is None:
                    raise HTTPException(status_code=422, detail=f"ROI {roi_uid} không hợp lệ cho gần xe")
                nm_patch = roi_nm_input.model_dump(exclude_unset=True)
                if not nm_patch:
                    continue
                existing_beh = (
                    roi_revs[roi_target.public_id].config.get("behaviors", {})
                    if roi_target.public_id in roi_revs
                    else {}
                )
                cur_nm = _effective_roi_near_moto(global_beh, existing_beh)
                candidate_nm = {**cur_nm, **nm_patch}
                if candidate_nm.get("enabled") and not candidate_nm.get("always_on", False) and not candidate_nm.get("schedules"):
                    raise HTTPException(
                        status_code=422,
                        detail=f"ROI {roi_target.name} cần Bật suốt (24/7) hoặc có ít nhất một khung giờ hoạt động",
                    )
                roi_revs[roi_target.public_id] = _upsert_roi_config_revision(
                    session,
                    roi=roi_target,
                    near_moto_patch=nm_patch,
                    actor_id=actor.id,
                    global_beh=global_beh,
                )
        cur = current_view[rule_key]
        enabled = cur["enabled"] if rule_patch.enabled is None else rule_patch.enabled
        mode = cur["mode"] if rule_patch.mode is None else rule_patch.mode
        if rule_patch.roi_ids is not None:
            roi_id_strs = [str(uid) for uid in rule_patch.roi_ids]
        elif mode == "full_frame":
            roi_id_strs = []
        else:
            roi_id_strs = list(cur["selected_roi_ids"])

        if mode == "full_frame" and roi_id_strs:
            raise HTTPException(status_code=422, detail=f"Luật {rule_key} toàn khung hình bắt buộc roi_ids rỗng")

        if mode == "selected_rois":
            if enabled and not roi_id_strs:
                raise HTTPException(status_code=422, detail=f"Cần chọn ít nhất một ROI đang bật cho {rule_key}")
            for rid_str in roi_id_strs:
                roi = user_rois.get(UUID(rid_str))
                if roi is None or not roi.enabled:
                    raise HTTPException(status_code=422, detail=f"ROI {rid_str} không hợp lệ hoặc đang tắt")
                if rule_key != "person_near_moto" and roi.rule_type != rule_key:
                    raise HTTPException(status_code=422, detail=f"ROI {rid_str} không thuộc loại {rule_key}")
                if enabled and rule_key == "restricted" and not roi.groups_forbidden:
                    raise HTTPException(status_code=422, detail=f"ROI vùng cấm {roi.name} thiếu nhóm bị cấm")
                if enabled and rule_key == "person_near_moto":
                    beh_ov = roi_revs[roi.public_id].config.get("behaviors", {}) if roi.public_id in roi_revs else {}
                    nm = _effective_roi_near_moto(global_beh, beh_ov)
                    if not nm["enabled"] or (not nm.get("always_on", False) and not nm["schedules"]):
                        raise HTTPException(
                            status_code=422,
                            detail=f"ROI {roi.name} chưa bật Hành vi gần xe hoặc thiếu lịch hoạt động",
                        )
        else:
            # mode == "full_frame"
            ff_params = rule_patch.full_frame_parameters
            sys_roi = sys_rois.get(rule_key)
            if rule_key == "intrusion":
                groups = (
                    list(ff_params.groups_watched)
                    if ff_params and ff_params.groups_watched is not None
                    else list(sys_roi.groups_watched)
                    if sys_roi is not None
                    else list(effective_ev["rules"]["intrusion"]["default_groups_watched"])
                )
                if enabled and not groups:
                    raise HTTPException(status_code=422, detail="Xâm nhập toàn khung cần nhóm theo dõi")
                if groups:
                    if sys_roi is None:
                        session.add(
                            Roi(
                                camera_id=camera.id,
                                name=f"{SYSTEM_ROI_NAME_PREFIX}{rule_key}",
                                rule_type="intrusion",
                                system_rule="intrusion",
                                polygon=FULL_FRAME_POLYGON,
                                coordinate_space=FULL_FRAME_SPACE,
                                groups_watched=groups,
                                groups_forbidden=[],
                                rule_parameters={},
                                enabled=True,
                            )
                        )
                    else:
                        sys_roi.groups_watched = groups
                        sys_roi.revision += 1
            elif rule_key == "restricted":
                groups = (
                    list(ff_params.groups_forbidden)
                    if ff_params and ff_params.groups_forbidden is not None
                    else list(sys_roi.groups_forbidden)
                    if sys_roi is not None
                    else []
                )
                if enabled and not groups:
                    raise HTTPException(
                        status_code=422,
                        detail="Vi phạm vùng cấm toàn khung chưa có nhóm bị cấm",
                    )
                if groups:
                    if sys_roi is None:
                        session.add(
                            Roi(
                                camera_id=camera.id,
                                name=f"{SYSTEM_ROI_NAME_PREFIX}{rule_key}",
                                rule_type="restricted",
                                system_rule="restricted",
                                polygon=FULL_FRAME_POLYGON,
                                coordinate_space=FULL_FRAME_SPACE,
                                groups_watched=[],
                                groups_forbidden=groups,
                                rule_parameters={},
                                enabled=True,
                            )
                        )
                    else:
                        sys_roi.groups_forbidden = groups
                        sys_roi.revision += 1
            elif rule_key == "loitering":
                groups = (
                    list(ff_params.groups_watched)
                    if ff_params and ff_params.groups_watched is not None
                    else list(sys_roi.groups_watched)
                    if sys_roi is not None
                    else list(effective_ev["rules"]["loitering"]["default_groups_watched"])
                )
                dwell = (
                    float(ff_params.dwell_seconds)
                    if ff_params and ff_params.dwell_seconds is not None
                    else float(sys_roi.rule_parameters["dwell_seconds"])
                    if sys_roi is not None and "dwell_seconds" in sys_roi.rule_parameters
                    else float(effective_ev["rules"]["loitering"]["duration_seconds"])
                )
                if enabled and (not groups or dwell <= 0):
                    raise HTTPException(status_code=422, detail="Lảng vảng toàn khung cần nhóm và ngưỡng > 0")
                if groups and dwell > 0:
                    if sys_roi is None:
                        session.add(
                            Roi(
                                camera_id=camera.id,
                                name=f"{SYSTEM_ROI_NAME_PREFIX}{rule_key}",
                                rule_type="loitering",
                                system_rule="loitering",
                                polygon=FULL_FRAME_POLYGON,
                                coordinate_space=FULL_FRAME_SPACE,
                                groups_watched=groups,
                                groups_forbidden=[],
                                rule_parameters={"dwell_seconds": dwell},
                                enabled=True,
                            )
                        )
                    else:
                        sys_roi.groups_watched = groups
                        sys_roi.rule_parameters = {**sys_roi.rule_parameters, "dwell_seconds": dwell}
                        sys_roi.revision += 1
            elif rule_key == "person_near_moto":
                existing_beh = roi_revs[sys_roi.public_id].config.get("behaviors", {}) if sys_roi and sys_roi.public_id in roi_revs else {}
                cur_nm = _effective_roi_near_moto(global_beh, existing_beh) if sys_roi else {**effective_beh["near_moto"], "enabled": False, "always_on": False, "schedules": []}
                nm_patch = ff_params.near_moto.model_dump(exclude_unset=True) if ff_params and ff_params.near_moto else {}
                candidate_nm = {**cur_nm, **nm_patch}
                if enabled and (not candidate_nm.get("enabled") or (not candidate_nm.get("always_on", False) and not candidate_nm.get("schedules"))):
                    raise HTTPException(
                        status_code=422,
                        detail="Gần xe toàn khung cần bật điều kiện vùng và bật suốt (24/7) hoặc có ít nhất một khung giờ",
                    )
                if enabled or nm_patch:
                    if sys_roi is None:
                        sys_roi = Roi(
                            camera_id=camera.id,
                            name=f"{SYSTEM_ROI_NAME_PREFIX}{rule_key}",
                            rule_type="behavior_only",
                            system_rule="person_near_moto",
                            polygon=FULL_FRAME_POLYGON,
                            coordinate_space=FULL_FRAME_SPACE,
                            groups_watched=[],
                            groups_forbidden=[],
                            rule_parameters={},
                            enabled=True,
                        )
                        session.add(sys_roi)
                        session.flush()
                    if nm_patch:
                        _upsert_roi_config_revision(
                            session,
                            roi=sys_roi,
                            near_moto_patch=nm_patch,
                            actor_id=actor.id,
                            global_beh=global_beh,
                        )

        if rule_key == "loitering":
            next_beh["roi_loitering"] = {**next_beh.get("roi_loitering", {}), "enabled": enabled}
            next_det["loitering"] = {"mode": mode, "roi_ids": roi_id_strs}
        else:
            next_det[rule_key] = {"enabled": enabled, "mode": mode, "roi_ids": roi_id_strs}

    if next_beh:
        next_cam_cfg["behaviors"] = next_beh
    if next_det:
        next_cam_cfg["detection"] = next_det

    try:
        if "behaviors" in next_cam_cfg:
            validate_scope(next_cam_cfg["behaviors"], "camera")
            validate_behavior_targets(session, "camera", camera.public_id, next_cam_cfg["behaviors"])
        if "detection" in next_cam_cfg:
            validate_detection_fragment(
                next_cam_cfg["detection"], "camera", session=session, camera_public_id=camera.public_id
            )
        validate_active_scopes(session, "camera", camera.public_id, next_cam_cfg)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    session.execute(
        update(ConfigRevision)
        .where(
            ConfigRevision.scope == "camera",
            ConfigRevision.scope_public_id == camera.public_id,
            ConfigRevision.is_active.is_(True),
        )
        .values(is_active=False)
    )
    session.add(
        ConfigRevision(
            scope="camera",
            scope_public_id=camera.public_id,
            revision=current_rev + 1,
            config_version="3.1.0",
            config=next_cam_cfg,
            checksum=config_checksum(next_cam_cfg),
            is_active=True,
            created_by_user_id=actor.id,
        )
    )
    session.commit()
    refreshed = _load_camera_scope_state(session, camera)
    return _build_detection_response(camera=camera, state=refreshed, redis=redis)
