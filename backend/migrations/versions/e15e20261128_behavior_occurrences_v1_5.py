"""Add behavior history, handling audit, and optional alert delivery references."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "e15e20261128"
down_revision = "d14e20261126"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "behavior_occurrences",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("occurrence_id", postgresql.UUID(), nullable=False, unique=True),
        sa.Column("camera_id", sa.BigInteger, sa.ForeignKey("cameras.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("roi_id", sa.BigInteger, sa.ForeignKey("rois.id", ondelete="RESTRICT")),
        sa.Column("camera_session_id", postgresql.UUID(), nullable=False),
        sa.Column("kind", sa.Text, nullable=False), sa.Column("subject_key", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("present_since", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("observed_duration_ms", sa.BigInteger, nullable=False),
        sa.Column("risk_level", sa.Text, nullable=False),
        sa.Column("handling_status", sa.Text, nullable=False, server_default="new"),
        sa.Column("handled_by_user_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("handled_at", sa.DateTime(timezone=True)), sa.Column("sequence", sa.BigInteger, nullable=False),
        sa.Column("config_checksum", sa.Text, nullable=False), sa.Column("snapshot_path", sa.Text),
        sa.Column("clip_path", sa.Text), sa.Column("details", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind IN ('long_presence','person_near_moto','gathering')", name="kind"),
        sa.CheckConstraint("(kind = 'person_near_moto') = (roi_id IS NOT NULL)", name="roi_scope"),
        sa.CheckConstraint("(status = 'active' AND ended_at IS NULL) OR (status = 'ended' AND ended_at IS NOT NULL)", name="lifecycle"),
        sa.CheckConstraint("observed_duration_ms >= 0 AND sequence >= 1 AND present_since <= started_at AND started_at <= last_observed_at AND (ended_at IS NULL OR ended_at >= last_observed_at)", name="observed_time"),
        sa.CheckConstraint("risk_level IN ('LOW','MEDIUM','HIGH','CRITICAL')", name="risk"),
        sa.CheckConstraint("handling_status IN ('new','acknowledged','resolved','dismissed','false_alarm')", name="handling"),
        sa.CheckConstraint("(handling_status = 'new' AND handled_at IS NULL AND handled_by_user_id IS NULL) OR (handling_status <> 'new' AND handled_at IS NOT NULL AND handled_by_user_id IS NOT NULL)", name="handling_actor"),
    )
    op.create_index("ix_behavior_occurrences_scope_time", "behavior_occurrences", ["camera_id", "kind", sa.text("started_at DESC")])
    op.create_index("uq_behavior_occurrences_active_subject", "behavior_occurrences",
                    ["camera_id", "camera_session_id", "kind", "subject_key"], unique=True,
                    postgresql_where=sa.text("status = 'active'"))
    op.create_table(
        "behavior_handling_transitions",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("occurrence_id", sa.BigInteger, sa.ForeignKey("behavior_occurrences.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("actor_user_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("from_status", sa.Text, nullable=False), sa.Column("to_status", sa.Text, nullable=False),
        sa.Column("note", sa.Text), sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_behavior_handling_transitions_occurrence_id", "behavior_handling_transitions", ["occurrence_id"])
    op.add_column("alert_deliveries", sa.Column("behavior_occurrence_id", sa.BigInteger))
    op.create_foreign_key(op.f("fk_alert_deliveries_behavior_occurrence_id_behavior_occurrences"), "alert_deliveries",
                          "behavior_occurrences", ["behavior_occurrence_id"], ["id"], ondelete="RESTRICT")
    op.create_unique_constraint("uq_alert_delivery_behavior_channel", "alert_deliveries", ["behavior_occurrence_id", "channel_id"])
    op.create_check_constraint(op.f("ck_alert_deliveries_single_subject"), "alert_deliveries", "event_id IS NULL OR behavior_occurrence_id IS NULL")


def downgrade():
    op.execute("LOCK TABLE behavior_occurrences IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM behavior_occurrences) THEN
        RAISE EXCEPTION 'Cannot downgrade while behavior history exists'; END IF; END $$;""")
    op.drop_constraint(op.f("ck_alert_deliveries_single_subject"), "alert_deliveries", type_="check")
    op.drop_constraint("uq_alert_delivery_behavior_channel", "alert_deliveries", type_="unique")
    op.drop_constraint(op.f("fk_alert_deliveries_behavior_occurrence_id_behavior_occurrences"), "alert_deliveries", type_="foreignkey")
    op.drop_column("alert_deliveries", "behavior_occurrence_id")
    op.drop_table("behavior_handling_transitions")
    op.drop_table("behavior_occurrences")
