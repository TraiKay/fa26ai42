import json
from math import isfinite
import re
from uuid import UUID

from sqlalchemy import select

from fa26ai42_backend.configuration import ROOT, merge
from fa26ai42_backend.models import AlertChannel, Camera, ConfigRevision, Roi

CAMERA_ROOTS = {"tracking", "presence", "roi_loitering", "timing", "gathering"}
ROI_ROOTS = {"near_moto"}
GLOBAL_ROOTS = CAMERA_ROOTS | ROI_ROOTS | {"levels_by_kind", "channels_by_kind", "history_update_seconds", "evidence"}
SCHEDULE_TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]\Z")


def behavior_defaults():
    return json.loads((ROOT / "config/behaviors.yaml").read_text(encoding="utf-8"))


def validate_scope(fragment, scope):
    visible = {"global": GLOBAL_ROOTS, "camera": CAMERA_ROOTS, "roi": ROI_ROOTS}[scope]
    if not isinstance(fragment, dict) or set(fragment) - visible:
        raise ValueError("Phạm vi cấu hình hành vi không hợp lệ")
    presence = fragment.get("presence", {})
    if not isinstance(presence, dict) or (scope == "camera" and "classes" in presence):
        raise ValueError("Class chỉ được chọn ở cấu hình chung")


def _validate(effective, defaults, parent=""):
    for key, baseline in defaults.items():
        value = effective[key]
        name = f"{parent}{key}"
        if isinstance(baseline, dict):
            if not isinstance(value, dict):
                raise ValueError(f"Giá trị không hợp lệ: {name}")
            _validate(value, baseline, name + ".")
        elif type(baseline) is bool:
            if type(value) is not bool:
                raise ValueError(f"Cần bật/tắt cho {name}")
        elif type(baseline) in (float, int):
            if type(value) not in (float, int) or not 0 <= value <= 86400 or not isfinite(value) or (
                value == 0 and name not in ("evidence.pre_trigger_seconds", "evidence.post_trigger_seconds")
            ) or (key.endswith("_ratio") and value > 1):
                raise ValueError(f"Giá trị số không hợp lệ: {name}")
        elif parent == "levels_by_kind.":
            if value not in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
                raise ValueError(f"Mức độ không hợp lệ: {name}")
        elif parent == "channels_by_kind.":
            if not isinstance(value, list) or len(value) > 100 or any(not isinstance(v, str) or str(UUID(v)) != v for v in value):
                raise ValueError(f"Kênh không hợp lệ: {name}")
            if len(set(value)) != len(value):
                raise ValueError(f"Kênh trùng lặp: {name}")


def effective_behaviors(partials):
    defaults = behavior_defaults()
    value = defaults
    for fragment in partials:
        value = merge(value, fragment)
    _validate(value, defaults)
    if value["presence"]["classes"] != ["person"]:
        raise ValueError("Hiện diện lâu áp dụng cho class người")
    timing = value["timing"]
    if timing["max_observation_gap_seconds"] > timing["missing_grace_seconds"]:
        raise ValueError("Khoảng mất quan sát vượt thời gian chờ")
    schedules = value["near_moto"]["schedules"]
    if not isinstance(schedules, list) or len(schedules) > 24:
        raise ValueError("Lịch phải là danh sách tối đa 24 khung giờ")
    for slot in schedules:
        if not isinstance(slot, dict) or set(slot) != {"days", "start", "end"}:
            raise ValueError("Lịch cần có ngày và giờ đầu/cuối")
        days, start, end = slot["days"], slot["start"], slot["end"]
        if (not isinstance(days, list) or not days or any(type(day) is not int or not 1 <= day <= 7 for day in days)
            or len(set(days)) != len(days) or not isinstance(start, str) or not isinstance(end, str)
            or not SCHEDULE_TIME.fullmatch(start) or not SCHEDULE_TIME.fullmatch(end) or start == end):
            raise ValueError("Khung giờ hoặc ngày không hợp lệ")
    evidence = value["evidence"]
    if not 1 <= evidence["max_clip_seconds"] <= 15 or not 1 <= evidence["pre_trigger_seconds"] + evidence["post_trigger_seconds"] <= evidence["max_clip_seconds"]:
        raise ValueError("Clip hành vi tối đa 15 giây")
    if not 1 <= value["history_update_seconds"] <= 60:
        raise ValueError("Chu kỳ lịch sử từ 1 đến 60 giây")
    return value


def active_behavior_overrides(session):
    return {(row.scope, row.scope_public_id): row.config.get("behaviors", {})
            for row in session.scalars(select(ConfigRevision).where(ConfigRevision.is_active))}


def validate_behavior_targets(session, scope, target, config):
    active = active_behavior_overrides(session)
    active[scope, target] = config
    global_config = active.get(("global", None), {})
    effective = effective_behaviors([global_config])
    identifiers = {UUID(channel) for channels in effective["channels_by_kind"].values() for channel in channels}
    if identifiers and identifiers != set(session.scalars(select(AlertChannel.public_id).where(AlertChannel.public_id.in_(identifiers)))):
        raise ValueError("Kênh cảnh báo không tồn tại")
    for camera in session.scalars(select(Camera.public_id).where(Camera.deleted_at.is_(None))):
        effective_behaviors([global_config, active.get(("camera", camera), {})])
    for roi in session.scalars(select(Roi.public_id).where(Roi.deleted_at.is_(None))):
        override = active.get(("roi", roi), {})
        local = effective_behaviors([global_config, override])
        if override.get("near_moto", {}).get("enabled") and not local["near_moto"].get("always_on", False) and not local["near_moto"]["schedules"]:
            raise ValueError("ROI đã bật cần ít nhất một khung giờ")
