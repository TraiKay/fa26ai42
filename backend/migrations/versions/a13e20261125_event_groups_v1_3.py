"""Expand event grouping and false alarm audit; preserve legacy rows.

Revision ID: a13e20261125
Revises: 76ad87b294e0
"""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision = "a13e20261125"
down_revision = "76ad87b294e0"
branch_labels = None
depends_on = None


def stamps():
    return [sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)]


def handling_constraints(include_false_alarm):
    states = "'new', 'acknowledged', 'resolved', 'dismissed'"
    targets = "'acknowledged', 'resolved', 'dismissed'"
    if include_false_alarm:
        states += ", 'false_alarm'"
        targets += ", 'false_alarm'"
    for table, name, expression in (
        ("events", "handling_status_allowed", f"handling_status IN ({states})"),
        ("event_handling_transitions", "from_status_allowed", f"from_status IN ({states})"),
        ("event_handling_transitions", "to_status_allowed", f"to_status IN ({targets})"),
    ):
        physical = op.f(f"ck_{table}_{name}")
        op.drop_constraint(physical, table, type_="check")
        op.create_check_constraint(physical, table, expression)


def upgrade():
    op.create_table(
        "event_groups",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("public_id", postgresql.UUID(as_uuid=True), nullable=False, unique=True),
        sa.Column("camera_id", sa.BigInteger(), sa.ForeignKey("cameras.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("roi_id", sa.BigInteger(), sa.ForeignKey("rois.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("first_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_count", sa.BigInteger(), nullable=False),
        sa.Column("pending_count", sa.BigInteger(), nullable=False),
        sa.Column("max_risk_level", sa.Text(), nullable=False),
        sa.Column("representative_event_id", sa.BigInteger(), sa.ForeignKey("events.id", ondelete="RESTRICT")),
        sa.Column("revision", sa.BigInteger(), nullable=False),
        sa.Column("grouping_window_seconds", sa.Integer(), nullable=False),
        sa.Column("merged_into_id", sa.BigInteger(), sa.ForeignKey("event_groups.id", ondelete="RESTRICT")),
        *stamps(),
        sa.CheckConstraint("event_type IN ('intrusion', 'restricted', 'loitering')", name="event_type_allowed"),
        sa.CheckConstraint("first_started_at <= last_started_at", name="time_order"),
        sa.CheckConstraint("event_count > 0 AND pending_count >= 0 AND pending_count <= event_count", name="counts_valid"),
        sa.CheckConstraint("max_risk_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')", name="risk_level_allowed"),
        sa.CheckConstraint("revision >= 1 AND grouping_window_seconds > 0", name="revision_window_valid"),
        sa.CheckConstraint("merged_into_id IS NULL OR merged_into_id <> id", name="merge_not_self"),
    )
    op.create_index("ix_event_groups_scope_time", "event_groups", ["camera_id", "roi_id", "event_type", "last_started_at"])
    op.create_index("ix_event_groups_priority", "event_groups", [sa.text("(pending_count > 0)"), "max_risk_level", sa.text("last_started_at DESC"), "public_id"])
    op.create_index("ix_event_groups_merged_into_id", "event_groups", ["merged_into_id"])
    op.add_column("events", sa.Column("group_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key("fk_events_group_id_event_groups", "events", "event_groups", ["group_id"], ["id"], ondelete="RESTRICT")
    op.create_index("ix_events_group_id", "events", ["group_id"])
    op.create_table(
        "event_group_handling_operations",
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("requested_group_id", sa.BigInteger(), sa.ForeignKey("event_groups.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("actor_user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("expected_revision", sa.BigInteger(), nullable=False),
        sa.Column("request_checksum", sa.Text(), nullable=False),
        sa.Column("target_status", sa.Text(), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("result", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("expected_revision >= 1", name="revision_valid"),
        sa.CheckConstraint("target_status IN ('resolved', 'false_alarm')", name="target_status_allowed"),
        sa.CheckConstraint("note IS NULL OR length(note) <= 2000", name="note_length"),
    )
    op.add_column("event_handling_transitions", sa.Column("batch_operation_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(op.f("fk_event_handling_transitions_batch_operation_id_event_group_handling_operations"), "event_handling_transitions", "event_group_handling_operations", ["batch_operation_id"], ["operation_id"], ondelete="RESTRICT")
    op.create_table(
        "event_evidence",
        sa.Column("event_id", sa.BigInteger(), sa.ForeignKey("events.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("full_snapshot_path", sa.Text()),
        sa.Column("bbox_at_capture", postgresql.JSONB()),
        sa.Column("source_width", sa.Integer()),
        sa.Column("source_height", sa.Integer()),
        sa.Column("captured_at", sa.DateTime(timezone=True)),
        *stamps(),
        sa.CheckConstraint(
            "(full_snapshot_path IS NULL AND bbox_at_capture IS NULL AND source_width IS NULL AND source_height IS NULL AND captured_at IS NULL) OR "
            "(full_snapshot_path IS NOT NULL AND bbox_at_capture IS NOT NULL AND source_width IS NOT NULL AND source_height IS NOT NULL AND source_width > 0 AND source_height > 0 AND captured_at IS NOT NULL)",
            name="descriptor_complete"),
    )
    handling_constraints(True)


def downgrade():
    op.execute("LOCK TABLE events, event_groups, event_evidence, event_group_handling_operations, event_handling_transitions IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM event_groups) OR EXISTS (SELECT 1 FROM event_evidence)
           OR EXISTS (SELECT 1 FROM event_group_handling_operations)
           OR EXISTS (SELECT 1 FROM events WHERE handling_status = 'false_alarm')
           OR EXISTS (SELECT 1 FROM event_handling_transitions WHERE from_status = 'false_alarm' OR to_status = 'false_alarm') THEN
            RAISE EXCEPTION 'Cannot downgrade while grouping, evidence or false alarm data exists';
        END IF;
    END $$;""")
    handling_constraints(False)
    op.drop_constraint(op.f("fk_event_handling_transitions_batch_operation_id_event_group_handling_operations"), "event_handling_transitions", type_="foreignkey")
    op.drop_column("event_handling_transitions", "batch_operation_id")
    op.drop_table("event_group_handling_operations")
    op.drop_table("event_evidence")
    op.drop_constraint(op.f("fk_events_group_id_event_groups"), "events", type_="foreignkey")
    op.drop_index("ix_events_group_id", table_name="events")
    op.drop_column("events", "group_id")
    op.drop_table("event_groups")
