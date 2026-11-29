from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from fa26ai42_backend.behavior_contract import BehaviorTransition
from fa26ai42_backend.models import AlertChannel, AlertDelivery, BehaviorOccurrence, Camera, ConfigRevision, Roi


class MissingBehaviorStart(ValueError):
    """An out-of-order transition can be retried once its start is committed."""


class BehaviorIngestion:
    def ingest(self, session: Session, payload: dict) -> BehaviorOccurrence:
        message = BehaviorTransition.model_validate(payload)
        camera = session.scalar(select(Camera).where(Camera.public_id == message.camera_id))
        if camera is None:
            raise ValueError("Camera không tồn tại")
        roi_id = None
        if message.roi_id is not None:
            roi_id = session.scalar(select(Roi.id).where(Roi.public_id == message.roi_id, Roi.camera_id == camera.id))
            if roi_id is None:
                raise ValueError("ROI không thuộc camera")
        session.execute(select(func.pg_advisory_xact_lock(camera.id)))
        subject = (camera.id, roi_id, message.camera_session_id, message.kind, message.subject_key)
        event = session.scalar(select(BehaviorOccurrence).where(BehaviorOccurrence.occurrence_id == message.occurrence_id)
                               .with_for_update())
        is_start = event is None
        if is_start:
            if message.lifecycle != "start":
                raise MissingBehaviorStart("Chưa có start")
            event = BehaviorOccurrence(
                occurrence_id=message.occurrence_id, camera_id=camera.id, roi_id=roi_id,
                camera_session_id=message.camera_session_id, kind=message.kind, subject_key=message.subject_key,
                status="active", present_since=message.present_since, started_at=message.started_at,
                risk_level=message.risk_level, config_checksum=message.config_checksum,
            )
            session.add(event)
        else:
            if subject != (event.camera_id, event.roi_id, event.camera_session_id, event.kind, event.subject_key):
                raise ValueError("Không được đổi đối tượng của lượt")
            if event.sequence >= message.sequence or event.status == "ended":
                return event
            if ((event.started_at, event.present_since, event.risk_level, event.config_checksum)
                != (message.started_at, message.present_since, message.risk_level, message.config_checksum)
                or message.last_observed_at < event.last_observed_at or message.observed_duration_ms < event.observed_duration_ms):
                raise ValueError("Không được sửa sự kiện gốc hoặc đưa thời gian về trước")
        event.last_observed_at = message.last_observed_at
        event.ended_at = message.ended_at
        event.observed_duration_ms = message.observed_duration_ms
        event.sequence = message.sequence
        event.status = "ended" if message.ended_at is not None else "active"
        event.snapshot_path = message.media.snapshot_path or event.snapshot_path
        event.clip_path = message.media.clip_path or event.clip_path
        event.details = {"person_track_ids": message.person_track_ids, "vehicle_track_id": message.vehicle_track_id,
                         "group_id": str(message.group_id) if message.group_id else None, "end_reason": message.end_reason}
        if is_start:
            session.flush()
            _enqueue_deliveries(session, event)
        return event


def _enqueue_deliveries(session: Session, event: BehaviorOccurrence) -> None:
    config = session.scalar(select(ConfigRevision.config).where(ConfigRevision.scope == "global", ConfigRevision.is_active)) or {}
    channels = [UUID(value) for value in config.get("behaviors", {}).get("channels_by_kind", {}).get(event.kind, [])]
    if channels:
        statement = insert(AlertDelivery).from_select(
            ("behavior_occurrence_id", "channel_id", "status"),
            select(literal(event.id), AlertChannel.id, literal("pending")).where(
                AlertChannel.enabled, AlertChannel.public_id.in_(channels)
            ),
        )
        session.execute(statement.on_conflict_do_nothing(constraint="uq_alert_delivery_behavior_channel"))


def expire_stale_behaviors(session: Session, now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    config = session.scalar(select(ConfigRevision.config).where(ConfigRevision.scope == "global", ConfigRevision.is_active)) or {}
    expiry_seconds = 3 * config.get("behaviors", {}).get("history_update_seconds", 5) + 15
    stale = session.scalars(select(BehaviorOccurrence).where(
        BehaviorOccurrence.status == "active", BehaviorOccurrence.updated_at < now - timedelta(seconds=expiry_seconds)
    ).order_by(BehaviorOccurrence.updated_at).limit(100).with_for_update(skip_locked=True))
    for event in stale:
        event.status = "ended"
        event.ended_at = event.last_observed_at
        event.details = {**event.details, "end_reason": "source_failed"}
