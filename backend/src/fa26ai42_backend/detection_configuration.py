"""Detection policy defaults, scope validation and status TTL resolution (Config 3.1.0)."""
from __future__ import annotations

import json
from math import isfinite
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from fa26ai42_backend.configuration import ROOT, merge
from fa26ai42_backend.models import Camera, Roi

DETECTION_ROI_RULES = ("intrusion", "restricted", "loitering", "person_near_moto")
SYSTEM_ROI_NAME_PREFIX = "__system__:full_frame:"


def format_roi_display_name(
    name: str | None,
    *,
    fallback: str = "Toàn khung hình",
) -> str | None:
    """Return a human-readable ROI name, hiding internal full-frame markers."""
    if name is None:
        return None
    cleaned = " ".join(name.split())
    if cleaned.startswith(SYSTEM_ROI_NAME_PREFIX):
        return fallback
    return cleaned or None


def detection_defaults() -> dict[str, Any]:
    return json.loads((ROOT / "config/detection.yaml").read_text(encoding="utf-8"))


def status_settings(global_config: dict[str, Any] | None) -> dict[str, float]:
    base = detection_defaults()["status"]
    override = (global_config or {}).get("detection", {}).get("status", {})
    if not isinstance(override, dict):
        return dict(base)
    return merge(base, override)


def _validate_status_fragment(status_cfg: Any) -> None:
    if not isinstance(status_cfg, dict) or set(status_cfg) - {"publish_interval_seconds", "ttl_seconds"}:
        raise ValueError("detection.status chỉ nhận publish_interval_seconds và ttl_seconds")
    merged = merge(detection_defaults()["status"], status_cfg)
    interval = merged["publish_interval_seconds"]
    ttl = merged["ttl_seconds"]
    if (
        type(interval) not in (int, float)
        or type(ttl) not in (int, float)
        or not isfinite(interval)
        or not isfinite(ttl)
        or not (0 < interval <= 3600)
        or not (0 < ttl <= 3600)
        or interval >= ttl
    ):
        raise ValueError("publish_interval_seconds phải dương và nhỏ hơn ttl_seconds")


def validate_detection_fragment(
    fragment: Any,
    scope: str,
    *,
    session: Session | None = None,
    camera_public_id: UUID | None = None,
) -> None:
    if not isinstance(fragment, dict):
        raise ValueError("Cấu hình detection phải là object")
    if scope == "roi":
        raise ValueError("ROI không hỗ trợ mục detection")
    if scope == "global":
        if set(fragment) - {"status"}:
            raise ValueError("Phạm vi toàn hệ thống chỉ cho phép detection.status")
        if "status" in fragment:
            _validate_status_fragment(fragment["status"])
        return
    if scope != "camera":
        raise ValueError("Phạm vi detection không hợp lệ")
    if set(fragment) - set(DETECTION_ROI_RULES):
        raise ValueError("Cấu hình detection camera chứa luật không hợp lệ")

    camera_rois: dict[UUID, Roi] | None = None
    if session is not None and camera_public_id is not None:
        camera_id = session.scalar(
            select(Camera.id).where(Camera.public_id == camera_public_id, Camera.deleted_at.is_(None))
        )
        if camera_id is not None:
            rows = session.scalars(
                select(Roi).where(Roi.camera_id == camera_id, Roi.deleted_at.is_(None))
            ).all()
            camera_rois = {row.public_id: row for row in rows}

    for rule_key, rule_cfg in fragment.items():
        if not isinstance(rule_cfg, dict):
            raise ValueError(f"Cấu hình detection.{rule_key} không hợp lệ")
        allowed = {"mode", "roi_ids"} if rule_key == "loitering" else {"enabled", "mode", "roi_ids"}
        if set(rule_cfg) - allowed:
            raise ValueError(f"detection.{rule_key} chứa khóa không hợp lệ")
        if "enabled" in rule_cfg and type(rule_cfg["enabled"]) is not bool:
            raise ValueError(f"detection.{rule_key}.enabled phải là boolean")
        mode = rule_cfg.get("mode")
        if mode is not None and mode not in ("full_frame", "selected_rois"):
            raise ValueError(f"detection.{rule_key}.mode không hợp lệ")
        if "roi_ids" in rule_cfg:
            roi_ids = rule_cfg["roi_ids"]
            if not isinstance(roi_ids, list) or len(roi_ids) > 200:
                raise ValueError(f"detection.{rule_key}.roi_ids không hợp lệ")
            parsed: list[UUID] = []
            for raw in roi_ids:
                if not isinstance(raw, str):
                    raise ValueError(f"detection.{rule_key}.roi_ids phải là UUID")
                parsed_id = UUID(raw)
                if str(parsed_id) != raw:
                    raise ValueError(f"detection.{rule_key}.roi_ids chứa UUID không chuẩn")
                parsed.append(parsed_id)
            if len(set(parsed)) != len(parsed):
                raise ValueError(f"detection.{rule_key}.roi_ids bị trùng lặp")
            if mode == "full_frame" and parsed:
                raise ValueError(f"detection.{rule_key} toàn khung hình bắt buộc roi_ids rỗng")
            if camera_rois is not None:
                for roi_uuid in parsed:
                    roi = camera_rois.get(roi_uuid)
                    if roi is None or roi.system_rule is not None or not roi.enabled:
                        raise ValueError(f"ROI {roi_uuid} không hợp lệ hoặc đang tắt")
                    if rule_key != "person_near_moto" and roi.rule_type != rule_key:
                        raise ValueError(f"ROI {roi_uuid} không khớp loại luật {rule_key}")
                    if rule_key == "person_near_moto" and roi.rule_type == "behavior_only":
                        raise ValueError(f"ROI hệ thống {roi_uuid} không thể gán thành ROI người dùng")

