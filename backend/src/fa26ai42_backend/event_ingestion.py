from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID

from jsonschema import Draft202012Validator, FormatChecker
from sqlalchemy import select
from sqlalchemy.orm import Session

from fa26ai42_backend.alert_deliveries import enqueue_event_deliveries
from fa26ai42_backend.models import Camera, Event, EventEvidence, EventTransition, Roi
from fa26ai42_backend.event_groups import refresh_legacy_group, lock_key


CLASS_MAPPING = {
    0: ("moto", "two_wheelers"),
    1: ("truck", "four_wheelers"),
    2: ("bus", "four_wheelers"),
    3: ("person", "people"),
    4: ("car", "four_wheelers"),
}
RISK_LEVELS = ((0, 24, "LOW"), (25, 49, "MEDIUM"), (50, 74, "HIGH"), (75, 100, "CRITICAL"))


def default_event_schema_path() -> Path:
    return Path(__file__).resolve().parents[3] / "docs" / "contracts" / "event-schema-v1.json"


class EventContractError(ValueError):
    pass


class EventReferenceError(EventContractError):
    pass


@dataclass(frozen=True, slots=True)
class IngestionResult:
    event_id: UUID
    lifecycle: str
    transition_created: bool


def parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def expected_risk_level(score: int) -> str:
    for minimum, maximum, level in RISK_LEVELS:
        if minimum <= score <= maximum:
            return level
    raise EventContractError("risk.score nằm ngoài 0-100")


def validate_relative_media_path(value: str | None) -> None:
    if value is None:
        return
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or "\\" in value
        or ":" in value
        or ".." in path.parts
        or value.startswith("~")
    ):
        raise EventContractError("media path phải là đường dẫn tương đối an toàn")


class EventIngestionService:
    """Validate and persist one event transition without committing the session."""

    def __init__(self, schema_path: str | Path) -> None:
        import json

        path = Path(schema_path)
        schema = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        self._validator = Draft202012Validator(schema, format_checker=FormatChecker())
        contracts = default_event_schema_path().parent
        profile = json.loads((contracts / "event-attributes-schema-v1.1.json").read_text(encoding="utf-8"))
        self._attributes_validator = Draft202012Validator(profile, format_checker=FormatChecker())
        self._compatibility_scores = json.loads((contracts / "examples/events-config-v2.json").read_text(encoding="utf-8"))["risk"]["compatibility_scores"]

    def validate(self, payload: dict[str, Any]) -> None:
        errors = sorted(self._validator.iter_errors(payload), key=lambda item: list(item.path))
        if errors:
            first = errors[0]
            location = ".".join(str(part) for part in first.path) or "payload"
            raise EventContractError(f"event schema không hợp lệ tại {location}: {first.message}")

        tracked_object = payload["object"]
        mapped_name, mapped_group = CLASS_MAPPING[tracked_object["class_id"]]
        if tracked_object["class_name"] != mapped_name or tracked_object["group"] != mapped_group:
            raise EventContractError("object class_id, class_name và group không khớp class mapping")
        bbox = tracked_object["bbox"]
        if bbox["x2"] < bbox["x1"] or bbox["y2"] < bbox["y1"]:
            raise EventContractError("object.bbox không hợp lệ")

        risk = payload["risk"]
        if risk["level"] != expected_risk_level(risk["score"]):
            raise EventContractError("risk.level không khớp risk.score")

        expected_dedup = ":".join(
            (
                payload["camera_id"],
                payload["roi_id"],
                payload["event_type"],
                payload["canonical_track_id"],
            )
        )
        if payload["dedup_key"] != expected_dedup:
            raise EventContractError("dedup_key không khớp bốn trường hợp đồng")

        timestamps = payload["timestamps"]
        started_at = parse_timestamp(timestamps["started_at"])
        observed_at = parse_timestamp(timestamps["last_observed_at"])
        if observed_at < started_at:
            raise EventContractError("timestamps.last_observed_at trước started_at")
        if timestamps["ended_at"] is not None:
            ended_at = parse_timestamp(timestamps["ended_at"])
            if ended_at < observed_at:
                raise EventContractError("timestamps.ended_at trước last_observed_at")

        validate_relative_media_path(payload["media"]["snapshot_path"])
        validate_relative_media_path(payload["media"]["clip_path"])
        self._validate_attributes(payload)

    def _validate_attributes(self, payload: dict[str, Any]) -> None:
        attributes = payload["attributes"]
        errors = list(self._attributes_validator.iter_errors(attributes))
        if errors:
            raise EventContractError("Profile bằng chứng hoặc mức độ không hợp lệ")
        capture = attributes.get("evidence")
        if capture is not None:
            validate_relative_media_path(capture["full_snapshot_path"])
            box = capture["bbox_at_capture"]
            if not all(math.isfinite(value) for value in box.values()) or not (
                0 <= box["x1"] < box["x2"] <= capture["source_width"]
                and 0 <= box["y1"] < box["y2"] <= capture["source_height"]
            ):
                raise EventContractError("Bbox lúc chụp không nằm trong kích thước ảnh")
            if parse_timestamp(capture["captured_at"]) != parse_timestamp(payload["timestamps"]["started_at"]):
                raise EventContractError("Ảnh toàn khung không thuộc frame bắt đầu sự kiện")
        policy = attributes.get("risk_policy")
        if policy is not None and (
            policy["event_type"] != payload["event_type"]
            or policy["level"] != payload["risk"]["level"]
            or payload["risk"]["score"] != self._compatibility_scores[policy["level"]]
        ):
            raise EventContractError("Mức độ không khớp policy cố định của sự kiện")

    def _merged_attributes(self, event: Event, payload: dict[str, Any]) -> dict[str, Any]:
        previous = event.event_metadata.get("attributes", {})
        attributes = copy.deepcopy(payload["attributes"])
        for key in ("evidence", "risk_policy"):
            saved = previous.get(key)
            if saved is not None:
                supplied = attributes.get(key)
                if supplied is not None and supplied != saved:
                    raise EventContractError("Descriptor bằng chứng/policy của event là bất biến")
                attributes[key] = copy.deepcopy(saved)
        if previous.get("risk_policy") is not None and (
            payload["risk"]["score"] != event.risk_score or payload["risk"]["level"] != event.risk_level
        ):
            raise EventContractError("Không được đổi mức độ đã chốt lúc start")
        return attributes

    def _persist_evidence(self, session: Session, event: Event, attributes: dict[str, Any]) -> bool:
        capture = attributes.get("evidence")
        if capture is None:
            return False
        stored = session.get(EventEvidence, event.id)
        values = {key: capture[key] for key in ("full_snapshot_path", "bbox_at_capture", "source_width", "source_height")}
        values["captured_at"] = parse_timestamp(capture["captured_at"])
        if stored is not None:
            if any(getattr(stored, key) != value for key, value in values.items()):
                raise EventContractError("Ảnh toàn khung đã có descriptor khác")
            return False
        session.add(EventEvidence(event_id=event.id, **values))
        return True

    def ingest(self, session: Session, payload: dict[str, Any]) -> IngestionResult:
        self.validate(payload)
        event_uuid = UUID(payload["event_id"])
        camera_uuid = UUID(payload["camera_id"])
        roi_uuid = UUID(payload["roi_id"])
        lifecycle = payload["lifecycle"]
        timestamps = payload["timestamps"]
        occurred_at = parse_timestamp(
            timestamps["started_at"]
            if lifecycle == "start"
            else timestamps["ended_at"]
            if lifecycle == "end"
            else timestamps["last_observed_at"]
        )

        camera = session.scalar(select(Camera).where(Camera.public_id == camera_uuid))
        roi = session.scalar(select(Roi).where(Roi.public_id == roi_uuid))
        if camera is None or roi is None or roi.camera_id != camera.id:
            raise EventReferenceError("camera_id/roi_id không tồn tại hoặc không cùng camera")

        lock_key(session, camera.id, roi.id, payload["event_type"])

        event = session.scalar(
            select(Event).where(Event.event_id == event_uuid).with_for_update()
        )
        is_new = event is None
        if is_new:
            if lifecycle != "start":
                raise EventContractError("Event phải bắt đầu bằng lifecycle start")
            event = Event(
                event_id=event_uuid,
                schema_version=payload["schema_version"],
                camera_id=camera.id,
                roi_id=roi.id,
                canonical_track_id=payload["canonical_track_id"],
                event_type=payload["event_type"],
                status="active",
                object_class=payload["object"]["class_name"],
                object_group=payload["object"]["group"],
                confidence=Decimal(str(payload["object"]["confidence"])),
                bbox=payload["object"]["bbox"],
                foot_point=payload["object"]["foot_point"],
                risk_score=payload["risk"]["score"],
                risk_level=payload["risk"]["level"],
                dedup_key=payload["dedup_key"],
                started_at=parse_timestamp(timestamps["started_at"]),
                last_observed_at=parse_timestamp(timestamps["last_observed_at"]),
                ended_at=None,
                snapshot_path=payload["media"]["snapshot_path"],
                clip_path=payload["media"]["clip_path"],
                event_metadata={
                    "attributes": payload["attributes"],
                    "risk_factors": payload["risk"]["factors"],
                },
            )
            session.add(event)
            session.flush()
            enqueue_event_deliveries(session, event.id)
        else:
            immutable = (
                event.camera_id == camera.id
                and event.roi_id == roi.id
                and event.event_type == payload["event_type"]
                and event.canonical_track_id == payload["canonical_track_id"]
                and event.dedup_key == payload["dedup_key"]
            )
            if not immutable:
                raise EventContractError("Event transition thay đổi trường định danh bất biến")

        attributes = self._merged_attributes(event, payload)
        duplicate = session.scalar(
            select(EventTransition.id).where(
                EventTransition.event_id == event.id,
                EventTransition.lifecycle == lifecycle,
                EventTransition.occurred_at == occurred_at,
            )
        )
        if duplicate is not None:
            return IngestionResult(event_uuid, lifecycle, False)

        evidence_created = self._persist_evidence(session, event, attributes)
        previous_status = event.status
        previous_risk = event.risk_level
        event.status = "ended" if lifecycle == "end" else "active"
        event.object_class = payload["object"]["class_name"]
        event.object_group = payload["object"]["group"]
        event.confidence = Decimal(str(payload["object"]["confidence"]))
        event.bbox = payload["object"]["bbox"]
        event.foot_point = payload["object"]["foot_point"]
        event.risk_score = payload["risk"]["score"]
        event.risk_level = payload["risk"]["level"]
        event.last_observed_at = parse_timestamp(timestamps["last_observed_at"])
        event.ended_at = (
            parse_timestamp(timestamps["ended_at"]) if timestamps["ended_at"] else None
        )
        event.snapshot_path = payload["media"]["snapshot_path"]
        event.clip_path = payload["media"]["clip_path"]
        event.event_metadata = {
            "attributes": attributes,
            "risk_factors": payload["risk"]["factors"],
        }
        session.add(
            EventTransition(
                event_id=event.id,
                lifecycle=lifecycle,
                occurred_at=occurred_at,
                payload=copy.deepcopy(payload),
            )
        )
        session.flush()
        meaningful_change = evidence_created or previous_status != event.status or previous_risk != event.risk_level
        if not is_new and meaningful_change:
            event.revision += 1
        refresh_legacy_group(session, event, force_revision=meaningful_change)
        return IngestionResult(event_uuid, lifecycle, True)

