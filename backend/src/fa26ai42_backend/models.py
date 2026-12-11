from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    Index,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from fa26ai42_backend.db import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'user')", name="role_allowed"),
        Index(
            "uq_users_username_active",
            "username",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_users_role_is_active", "role", "is_active"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, unique=True, default=uuid.uuid4
    )
    username: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Camera(TimestampMixin, Base):
    __tablename__ = "cameras"
    __table_args__ = (
        CheckConstraint("source_type IN ('rtsp', 'file')", name="source_type_allowed"),
        CheckConstraint(
            "health_status IN ('unknown', 'online', 'offline', 'degraded')",
            name="health_status_allowed",
        ),
        Index("ix_cameras_enabled_health_status", "enabled", "health_status"),
        Index(
            "uq_cameras_name_active",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, unique=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(Text, nullable=False)
    source_uri: Mapped[str] = mapped_column(Text, nullable=False)
    secret_ref: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    health_status: Mapped[str] = mapped_column(
        Text, nullable=False, default="unknown", server_default=text("'unknown'")
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Roi(TimestampMixin, Base):
    __tablename__ = "rois"
    __table_args__ = (
        CheckConstraint(
            "rule_type IN ('intrusion', 'restricted', 'loitering', 'behavior_only')",
            name="rule_type_allowed",
        ),
        CheckConstraint(
            "system_rule IS NULL OR system_rule IN ('intrusion', 'restricted', 'loitering', 'person_near_moto')",
            name="system_rule_allowed",
        ),
        CheckConstraint(
            "system_rule IS NULL OR "
            "(system_rule IN ('intrusion', 'restricted', 'loitering') AND rule_type = system_rule) OR "
            "(system_rule = 'person_near_moto' AND rule_type = 'behavior_only')",
            name="system_rule_type_consistent",
        ),
        CheckConstraint(
            "jsonb_typeof(polygon) = 'array' AND jsonb_array_length(polygon) >= 3",
            name="polygon_minimum_three_points",
        ),
        CheckConstraint(
            "jsonb_typeof(coordinate_space) = 'object'",
            name="coordinate_space_object",
        ),
        CheckConstraint(
            "jsonb_typeof(groups_watched) = 'array' AND "
            "jsonb_typeof(groups_forbidden) = 'array'",
            name="groups_are_arrays",
        ),
        CheckConstraint(
            "(rule_type = 'intrusion' AND jsonb_array_length(groups_watched) > 0 "
            "AND jsonb_array_length(groups_forbidden) = 0) OR "
            "(rule_type = 'restricted' AND jsonb_array_length(groups_forbidden) > 0) OR "
            "(rule_type = 'loitering' AND jsonb_array_length(groups_watched) > 0 "
            "AND rule_parameters ? 'dwell_seconds') OR "
            "(rule_type = 'behavior_only' AND system_rule = 'person_near_moto' "
            "AND jsonb_array_length(groups_watched) = 0 AND jsonb_array_length(groups_forbidden) = 0)",
            name="rule_groups_consistent",
        ),
        CheckConstraint("revision >= 1", name="revision_positive"),
        Index("ix_rois_camera_id", "camera_id"),
        Index("ix_rois_camera_id_enabled", "camera_id", "enabled"),
        Index(
            "uq_rois_camera_name_active",
            "camera_id",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_rois_camera_system_rule",
            "camera_id",
            "system_rule",
            unique=True,
            postgresql_where=text("system_rule IS NOT NULL AND deleted_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, unique=True, default=uuid.uuid4
    )
    camera_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("cameras.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    rule_type: Mapped[str] = mapped_column(Text, nullable=False)
    system_rule: Mapped[str | None] = mapped_column(Text)
    polygon: Mapped[list[list[float]]] = mapped_column(JSONB, nullable=False)
    coordinate_space: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    groups_watched: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    groups_forbidden: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    rule_parameters: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    revision: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=1, server_default=text("1")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Event(TimestampMixin, Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('intrusion', 'restricted', 'loitering')",
            name="event_type_allowed",
        ),
        CheckConstraint("status IN ('active', 'ended')", name="status_allowed"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint("(deleted_at IS NULL) = (deleted_by_user_id IS NULL)", name="deletion_audit_complete"),
        CheckConstraint(
            "handling_status IN ('new', 'acknowledged', 'resolved', 'dismissed', 'false_alarm')",
            name="handling_status_allowed",
        ),
        CheckConstraint(
            "(handling_status = 'new' AND handled_by_user_id IS NULL AND handled_at IS NULL) OR "
            "(handling_status <> 'new' AND handled_by_user_id IS NOT NULL AND handled_at IS NOT NULL)",
            name="handling_actor_time_consistent",
        ),
        CheckConstraint(
            "object_class IN ('moto', 'truck', 'bus', 'person', 'car')",
            name="object_class_allowed",
        ),
        CheckConstraint(
            "object_group IN ('people', 'two_wheelers', 'four_wheelers')",
            name="object_group_allowed",
        ),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
        CheckConstraint("risk_score >= 0 AND risk_score <= 100", name="risk_score_range"),
        CheckConstraint(
            "risk_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="risk_level_allowed",
        ),
        CheckConstraint(
            "(status = 'active' AND ended_at IS NULL) OR "
            "(status = 'ended' AND ended_at IS NOT NULL)",
            name="status_ended_at_consistent",
        ),
        Index("ix_events_camera_id", "camera_id"),
        Index("ix_events_alert_feed", text("started_at DESC"), text("event_id DESC"),
              postgresql_where=text("deleted_at IS NULL")),
        Index("ix_events_alert_camera_feed", "camera_id", text("started_at DESC"), text("event_id DESC"),
              postgresql_where=text("deleted_at IS NULL")),
        Index("ix_events_roi_id", "roi_id"),
        Index(
            "ix_events_camera_status_started_at",
            "camera_id",
            "status",
            text("started_at DESC"),
        ),
        Index("ix_events_event_type_started_at", "event_type", text("started_at DESC")),
        Index("ix_events_risk_level_started_at", "risk_level", text("started_at DESC")),
        Index(
            "ix_events_handling_status_updated_at",
            "handling_status",
            text("updated_at DESC"),
        ),
        Index(
            "uq_events_active_dedup_key",
            "dedup_key",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, unique=True)
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1, server_default=text("1"))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"))
    group_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("event_groups.id", ondelete="RESTRICT", use_alter=True), index=True
    )
    schema_version: Mapped[str] = mapped_column(Text, nullable=False)
    camera_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("cameras.id", ondelete="RESTRICT"), nullable=False
    )
    roi_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("rois.id", ondelete="RESTRICT"), nullable=False
    )
    canonical_track_id: Mapped[str] = mapped_column(Text, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    handling_status: Mapped[str] = mapped_column(
        Text, nullable=False, default="new", server_default=text("'new'")
    )
    handled_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT")
    )
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    handling_note: Mapped[str | None] = mapped_column(Text)
    object_class: Mapped[str] = mapped_column(Text, nullable=False)
    object_group: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    bbox: Mapped[dict[str, float]] = mapped_column(JSONB, nullable=False)
    foot_point: Mapped[dict[str, float]] = mapped_column(JSONB, nullable=False)
    risk_score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    risk_level: Mapped[str] = mapped_column(Text, nullable=False)
    dedup_key: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    snapshot_path: Mapped[str | None] = mapped_column(Text)
    clip_path: Mapped[str | None] = mapped_column(Text)
    event_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )


class EventTransition(Base):
    __tablename__ = "event_transitions"
    __table_args__ = (
        CheckConstraint(
            "lifecycle IN ('start', 'update', 'end')", name="lifecycle_allowed"
        ),
        UniqueConstraint(
            "event_id", "lifecycle", "occurred_at", name="uq_event_transition_occurrence"
        ),
        Index("ix_event_transitions_event_id", "event_id"),
        Index("ix_event_transitions_event_id_occurred_at", "event_id", "occurred_at"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    event_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("events.id", ondelete="RESTRICT"), nullable=False
    )
    lifecycle: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class EventHandlingTransition(Base):
    __tablename__ = "event_handling_transitions"
    __table_args__ = (
        CheckConstraint(
            "from_status IN ('new', 'acknowledged', 'resolved', 'dismissed', 'false_alarm')",
            name="from_status_allowed",
        ),
        CheckConstraint(
            "to_status IN ('acknowledged', 'resolved', 'dismissed', 'false_alarm')",
            name="to_status_allowed",
        ),
        Index("ix_event_handling_transitions_event_id", "event_id"),
        Index(
            "ix_event_handling_transitions_handled_by_user_id",
            "handled_by_user_id",
        ),
        Index(
            "ix_event_handling_transitions_event_id_occurred_at",
            "event_id",
            "occurred_at",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    event_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("events.id", ondelete="RESTRICT"), nullable=False
    )
    from_status: Mapped[str] = mapped_column(Text, nullable=False)
    to_status: Mapped[str] = mapped_column(Text, nullable=False)
    handled_by_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    note: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    batch_operation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("event_group_handling_operations.operation_id", ondelete="RESTRICT")
    )


class EventGroup(TimestampMixin, Base):
    __tablename__ = "event_groups"
    __table_args__ = (
        CheckConstraint("event_type IN ('intrusion', 'restricted', 'loitering')", name="event_type_allowed"),
        CheckConstraint("first_started_at <= last_started_at", name="time_order"),
        CheckConstraint("event_count > 0 AND pending_count >= 0 AND pending_count <= event_count", name="counts_valid"),
        CheckConstraint("max_risk_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')", name="risk_level_allowed"),
        CheckConstraint("revision >= 1 AND grouping_window_seconds > 0", name="revision_window_valid"),
        CheckConstraint("merged_into_id IS NULL OR merged_into_id <> id", name="merge_not_self"),
        CheckConstraint("(deleted_at IS NULL) = (deleted_by_user_id IS NULL)", name="deletion_audit_complete"),
        Index("ix_event_groups_scope_time", "camera_id", "roi_id", "event_type", "last_started_at"),
        Index("ix_event_groups_visible_scope_time", "camera_id", "roi_id", "event_type", "last_started_at",
              postgresql_where=text("deleted_at IS NULL AND merged_into_id IS NULL")),
        Index("ix_event_groups_priority", text("(pending_count > 0)"), "max_risk_level", text("last_started_at DESC"), "public_id"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    public_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True, nullable=False, default=uuid.uuid4)
    camera_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cameras.id", ondelete="RESTRICT"), nullable=False)
    roi_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("rois.id", ondelete="RESTRICT"), nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    first_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    event_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    pending_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    max_risk_level: Mapped[str] = mapped_column(Text, nullable=False)
    representative_event_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("events.id", ondelete="RESTRICT"))
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1)
    grouping_window_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    merged_into_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("event_groups.id", ondelete="RESTRICT"), index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"))


class EventGroupHandlingOperation(Base):
    __tablename__ = "event_group_handling_operations"
    __table_args__ = (
        CheckConstraint("expected_revision >= 1", name="revision_valid"),
        CheckConstraint("target_status IN ('resolved', 'false_alarm')", name="target_status_allowed"),
        CheckConstraint("note IS NULL OR length(note) <= 2000", name="note_length"),
    )
    operation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    requested_group_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("event_groups.id", ondelete="RESTRICT"), nullable=False)
    actor_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    expected_revision: Mapped[int] = mapped_column(BigInteger, nullable=False)
    request_checksum: Mapped[str] = mapped_column(Text, nullable=False)
    target_status: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class EventEvidence(TimestampMixin, Base):
    __tablename__ = "event_evidence"
    __table_args__ = (
        CheckConstraint(
            "(full_snapshot_path IS NULL AND bbox_at_capture IS NULL AND source_width IS NULL AND source_height IS NULL AND captured_at IS NULL) OR "
            "(full_snapshot_path IS NOT NULL AND bbox_at_capture IS NOT NULL AND source_width IS NOT NULL AND source_height IS NOT NULL AND source_width > 0 AND source_height > 0 AND captured_at IS NOT NULL)",
            name="descriptor_complete",
        ),
    )
    event_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("events.id", ondelete="RESTRICT"), primary_key=True)
    full_snapshot_path: Mapped[str | None] = mapped_column(Text)
    bbox_at_capture: Mapped[dict[str, float] | None] = mapped_column(JSONB)
    source_width: Mapped[int | None] = mapped_column(Integer)
    source_height: Mapped[int | None] = mapped_column(Integer)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AlertChannel(TimestampMixin, Base):
    __tablename__ = "alert_channels"
    __table_args__ = (
        CheckConstraint(
            "channel_type IN ('dashboard', 'telegram', 'email')",
            name="channel_type_allowed",
        ),
        UniqueConstraint("name", name="uq_alert_channels_name"),
        Index("ix_alert_channels_enabled_channel_type", "enabled", "channel_type"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, unique=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    channel_type: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    settings: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    secret_ref: Mapped[str | None] = mapped_column(Text)


class BehaviorOccurrence(TimestampMixin, Base):
    __tablename__ = "behavior_occurrences"
    __table_args__ = (
        CheckConstraint("kind IN ('long_presence','person_near_moto','gathering')", name="kind"),
        CheckConstraint("(kind = 'person_near_moto') = (roi_id IS NOT NULL)", name="roi_scope"),
        CheckConstraint("(status = 'active' AND ended_at IS NULL) OR (status = 'ended' AND ended_at IS NOT NULL)", name="lifecycle"),
        CheckConstraint("observed_duration_ms >= 0 AND sequence >= 1 AND present_since <= started_at AND started_at <= last_observed_at AND (ended_at IS NULL OR ended_at >= last_observed_at)", name="observed_time"),
        CheckConstraint("risk_level IN ('LOW','MEDIUM','HIGH','CRITICAL')", name="risk"),
        CheckConstraint("handling_status IN ('new','acknowledged','resolved','dismissed','false_alarm')", name="handling"),
        CheckConstraint("(handling_status = 'new' AND handled_at IS NULL AND handled_by_user_id IS NULL) OR (handling_status <> 'new' AND handled_at IS NOT NULL AND handled_by_user_id IS NOT NULL)", name="handling_actor"),
        Index("ix_behavior_occurrences_scope_time", "camera_id", "kind", text("started_at DESC")),
        Index("ix_behavior_occurrences_alert_feed", text("started_at DESC"), text("occurrence_id DESC")),
        Index("ix_behavior_occurrences_alert_camera_feed", "camera_id", text("started_at DESC"), text("occurrence_id DESC")),
        Index("uq_behavior_occurrences_active_subject", "camera_id", "camera_session_id", "kind", "subject_key",
              unique=True, postgresql_where=text("status = 'active'")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurrence_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True, nullable=False)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="RESTRICT"), nullable=False)
    roi_id: Mapped[int | None] = mapped_column(ForeignKey("rois.id", ondelete="RESTRICT"))
    camera_session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    subject_key: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    present_since: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observed_duration_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    risk_level: Mapped[str] = mapped_column(Text, nullable=False)
    handling_status: Mapped[str] = mapped_column(Text, server_default="new", nullable=False)
    handled_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sequence: Mapped[int] = mapped_column(BigInteger, nullable=False)
    config_checksum: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_path: Mapped[str | None] = mapped_column(Text)
    clip_path: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class BehaviorHandlingTransition(Base):
    __tablename__ = "behavior_handling_transitions"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurrence_id: Mapped[int] = mapped_column(ForeignKey("behavior_occurrences.id", ondelete="RESTRICT"), index=True, nullable=False)
    actor_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    from_status: Mapped[str] = mapped_column(Text, nullable=False)
    to_status: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AlertDelivery(TimestampMixin, Base):
    __tablename__ = "alert_deliveries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'sending', 'sent', 'failed', 'rate_limited', 'uncertain')",
            name="status_allowed",
        ),
        CheckConstraint("attempt_count >= 0", name="attempt_count_nonnegative"),
        UniqueConstraint("event_id", "channel_id", name="uq_alert_delivery_event_channel"),
        UniqueConstraint("behavior_occurrence_id", "channel_id", name="uq_alert_delivery_behavior_channel"),
        CheckConstraint("event_id IS NULL OR behavior_occurrence_id IS NULL", name="single_subject"),
        Index("ix_alert_deliveries_event_id", "event_id"),
        Index("ix_alert_deliveries_channel_id", "channel_id"),
        Index("ix_alert_deliveries_status_next_attempt_at", "status", "next_attempt_at"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    event_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("events.id", ondelete="RESTRICT")
    )
    behavior_occurrence_id: Mapped[int | None] = mapped_column(ForeignKey("behavior_occurrences.id", ondelete="RESTRICT"))
    channel_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("alert_channels.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    attempt_count: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default=text("0")
    )
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(Text)


class ConfigRevision(Base):
    __tablename__ = "config_revisions"
    __table_args__ = (
        CheckConstraint("scope IN ('global', 'camera', 'roi')", name="scope_allowed"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint(
            "(scope = 'global' AND scope_public_id IS NULL) OR "
            "(scope IN ('camera', 'roi') AND scope_public_id IS NOT NULL)",
            name="scope_target_consistent",
        ),
        Index("ix_config_revisions_created_by_user_id", "created_by_user_id"),
        Index(
            "uq_config_revisions_target_revision",
            "scope",
            "scope_public_id",
            "revision",
            unique=True,
            postgresql_where=text("scope <> 'global'"),
        ),
        Index(
            "uq_config_revisions_global_revision",
            "scope",
            "revision",
            unique=True,
            postgresql_where=text("scope = 'global'"),
        ),
        Index(
            "uq_config_revisions_active_target",
            "scope",
            "scope_public_id",
            unique=True,
            postgresql_where=text("is_active AND scope <> 'global'"),
        ),
        Index(
            "uq_config_revisions_active_global",
            "scope",
            unique=True,
            postgresql_where=text("is_active AND scope = 'global'"),
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    scope_public_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False)
    config_version: Mapped[str] = mapped_column(Text, nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    checksum: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_by_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

