"""Add group soft-deletion audit; retain occurrences, evidence and history.

Revision ID: d14e20261126
Revises: a13e20261125
"""
from alembic import op
import sqlalchemy as sa

revision = "d14e20261126"
down_revision = "a13e20261125"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("event_groups", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("event_groups", sa.Column("deleted_by_user_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(op.f("fk_event_groups_deleted_by_user_id_users"), "event_groups", "users",
                          ["deleted_by_user_id"], ["id"], ondelete="RESTRICT")
    op.create_check_constraint(op.f("ck_event_groups_deletion_audit_complete"), "event_groups",
                               "(deleted_at IS NULL) = (deleted_by_user_id IS NULL)")
    op.create_index("ix_event_groups_visible_scope_time", "event_groups",
                    ["camera_id", "roi_id", "event_type", "last_started_at"],
                    postgresql_where=sa.text("deleted_at IS NULL AND merged_into_id IS NULL"))


def downgrade():
    op.execute("LOCK TABLE event_groups IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM event_groups WHERE deleted_at IS NOT NULL OR deleted_by_user_id IS NOT NULL) THEN
            RAISE EXCEPTION 'Cannot downgrade while group deletion audit exists';
        END IF;
    END $$;""")
    op.drop_index("ix_event_groups_visible_scope_time", table_name="event_groups")
    op.drop_constraint(op.f("ck_event_groups_deletion_audit_complete"), "event_groups", type_="check")
    op.drop_constraint(op.f("fk_event_groups_deleted_by_user_id_users"), "event_groups", type_="foreignkey")
    op.drop_column("event_groups", "deleted_by_user_id")
    op.drop_column("event_groups", "deleted_at")
