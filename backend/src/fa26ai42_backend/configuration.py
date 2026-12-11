"""Versioned defaults, strict overrides and effective-config checksums."""
from __future__ import annotations

import copy
import hashlib
import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[3]
AI_ROOTS = {"detector", "tracker", "association", "video"}
EVENT_ROOTS = {"rules", "timing", "risk", "media", "grouping"}


def config_checksum(config: dict) -> str:
    return hashlib.sha256(json.dumps(config, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf8")).hexdigest()


def defaults() -> tuple[dict, dict]:
    ai = json.loads((ROOT / "config/ai.yaml").read_text("utf8"))
    events = json.loads((ROOT / "config/events.yaml").read_text("utf8"))
    # Expansion is read-only until the coordinated v2 file activation.
    if events["schema_version"] == "1.0.0":
        events = json.loads((ROOT / "docs/contracts/examples/events-config-v2.json").read_text("utf8"))
    return ai, events


@lru_cache
def validator(name: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads((ROOT / "docs/contracts" / name).read_text("utf8")))


def merge(base: dict, override: dict) -> dict:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if key not in result:
            raise ValueError("Cấu hình chứa mục không được hỗ trợ")
        result[key] = merge(result[key], value) if isinstance(value, dict) and isinstance(result[key], dict) else copy.deepcopy(value)
    return result


def validate_override(config: dict, scope: str, *, config_version: str | None = None) -> None:
    json.dumps(config, allow_nan=False)
    if set(config) - AI_ROOTS - EVENT_ROOTS:
        raise ValueError("Nhóm cấu hình không được hỗ trợ")
    if scope != "global" and ("risk" in config or "grouping" in config):
        raise ValueError("Mức độ và gom nhóm chỉ được cấu hình toàn hệ thống")
    if scope == "roi" and set(config) & AI_ROOTS:
        raise ValueError("ROI chỉ ghi đè luật, thời gian và bằng chứng; detector/tracker thuộc camera")
    if "risk" in config and (not isinstance(config["risk"], dict) or set(config["risk"]) - {"levels_by_event_type"}):
        raise ValueError("Chỉ được chọn mức theo loại; không ghi đè công thức hoặc điểm tương thích")
    ai, events = defaults()
    event_version = "3.0.0" if config_version in ("3.0.0", "3.1.0") else "2.0.0" if config_version in ("2.0.0", "2.1.0") else None
    if event_version is not None and events["schema_version"] != event_version:
        example = "events-config-v3.json" if event_version == "3.0.0" else "events-config-v2.json"
        events = json.loads((ROOT / "docs/contracts/examples" / example).read_text("utf8"))
    for key, value in config.items():
        target = ai if key in AI_ROOTS else events
        target[key] = merge(target[key], value) if isinstance(value, dict) and isinstance(target[key], dict) else copy.deepcopy(value)
    validate_effective(ai, events)


def validate_effective(ai: dict, events: dict) -> None:
    event_schema = "events-config-schema-v3.json" if events.get("schema_version") == "3.0.0" else "events-config-schema-v2.json"
    for name, data in (("ai-config-schema-v1.1.json", ai), (event_schema, events)):
        if not validator(name).is_valid(data):
            raise ValueError("Giá trị cấu hình không hợp lệ theo schema")
    tracker, video = ai["tracker"], ai["video"]
    if tracker["track_low_threshold"] > tracker["track_high_threshold"] or video["reconnect_initial_delay_seconds"] > video["reconnect_max_delay_seconds"]:
        raise ValueError("Ngưỡng thấp/độ trễ ban đầu vượt ngưỡng cao/độ trễ tối đa")


def effective_config(overrides: list[dict]) -> dict:
    ai, events = defaults()
    for override in overrides:
        for key, value in override.items():
            if key in ("behaviors", "detection"):
                continue
            target = ai if key in AI_ROOTS else events
            if key not in AI_ROOTS | EVENT_ROOTS:
                raise ValueError("Cấu hình cũ cần được chuyển đổi trước khi sử dụng")
            target[key] = merge(target[key], value) if isinstance(value, dict) and isinstance(target[key], dict) else copy.deepcopy(value)
    validate_effective(ai, events)
    return {**ai, **events}


def validate_active_scopes(session, scope: str, target, config: dict) -> None:
    """A global edit must not invalidate a camera/ROI override already in use."""
    from sqlalchemy import select
    from fa26ai42_backend.models import Camera, ConfigRevision, Roi
    active = {(row.scope, row.scope_public_id): row.config for row in session.scalars(select(ConfigRevision).where(ConfigRevision.is_active))}
    active[scope, target] = config
    global_config = active.get(("global", None), {})
    effective_config([global_config])
    cameras = {row.id: row.public_id for row in session.scalars(select(Camera).where(Camera.deleted_at.is_(None)))}
    for camera in cameras.values():
        effective_config([global_config, active.get(("camera", camera), {})])
    for roi in session.scalars(select(Roi).where(Roi.deleted_at.is_(None))):
        if roi.camera_id in cameras:
            effective_config([global_config, active.get(("camera", cameras[roi.camera_id]), {}), active.get(("roi", roi.public_id), {})])
