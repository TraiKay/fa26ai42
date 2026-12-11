"""Add individual event visibility/revision and retain uncertain deliveries.

Existing event/group membership, audits, evidence and configuration are untouched.
"""
from alembic import op
import sqlalchemy as sa

revision = "f16e20261129"
down_revision = "e15e20261128"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("events", sa.Column("revision", sa.BigInteger(), nullable=False, server_default="1"))
    op.add_column("events", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("events", sa.Column("deleted_by_user_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(op.f("fk_events_deleted_by_user_id_users"), "events", "users",
                          ["deleted_by_user_id"], ["id"], ondelete="RESTRICT")
    op.create_check_constraint(op.f("ck_events_revision_positive"), "events", "revision >= 1")
    op.create_check_constraint(op.f("ck_events_deletion_audit_complete"), "events",
                               "(deleted_at IS NULL) = (deleted_by_user_id IS NULL)")
    op.create_index("ix_events_alert_feed", "events", [sa.text("started_at DESC"), sa.text("event_id DESC")],
                    postgresql_where=sa.text("deleted_at IS NULL"))
    op.create_index("ix_events_alert_camera_feed", "events",
                    ["camera_id", sa.text("started_at DESC"), sa.text("event_id DESC")],
                    postgresql_where=sa.text("deleted_at IS NULL"))
    op.create_index("ix_behavior_occurrences_alert_feed", "behavior_occurrences",
                    [sa.text("started_at DESC"), sa.text("occurrence_id DESC")])
    op.create_index("ix_behavior_occurrences_alert_camera_feed", "behavior_occurrences",
                    ["camera_id", sa.text("started_at DESC"), sa.text("occurrence_id DESC")])
    op.drop_constraint(op.f("ck_alert_deliveries_status_allowed"), "alert_deliveries", type_="check")
    op.create_check_constraint(op.f("ck_alert_deliveries_status_allowed"), "alert_deliveries",
                               "status IN ('pending', 'sending', 'sent', 'failed', 'rate_limited', 'uncertain')")


def downgrade():
    # Refuse a rollback that would erase new audit or unresolved sending outcomes.
    op.execute("LOCK TABLE events, alert_deliveries IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM events WHERE deleted_at IS NOT NULL OR deleted_by_user_id IS NOT NULL OR revision <> 1)
           OR EXISTS (SELECT 1 FROM alert_deliveries WHERE status = 'uncertain') THEN
            RAISE EXCEPTION 'Cannot downgrade while individual alert audit or uncertain delivery exists';
        END IF;
    END $$;""")
    op.drop_constraint(op.f("ck_alert_deliveries_status_allowed"), "alert_deliveries", type_="check")
    op.create_check_constraint(op.f("ck_alert_deliveries_status_allowed"), "alert_deliveries",
                               "status IN ('pending', 'sending', 'sent', 'failed', 'rate_limited')")
    op.drop_index("ix_behavior_occurrences_alert_camera_feed", table_name="behavior_occurrences")
    op.drop_index("ix_behavior_occurrences_alert_feed", table_name="behavior_occurrences")
    op.drop_index("ix_events_alert_camera_feed", table_name="events")
    op.drop_index("ix_events_alert_feed", table_name="events")
    op.drop_constraint(op.f("ck_events_deletion_audit_complete"), "events", type_="check")
    op.drop_constraint(op.f("ck_events_revision_positive"), "events", type_="check")
    op.drop_constraint(op.f("fk_events_deleted_by_user_id_users"), "events", type_="foreignkey")
    op.drop_column("events", "deleted_by_user_id")
    op.drop_column("events", "deleted_at")
    op.drop_column("events", "revision")
