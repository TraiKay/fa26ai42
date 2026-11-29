"""event handling schema v1.1

Revision ID: f4d2e6a1b903
Revises: 134311a92a89
Create Date: 2026-10-29 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f4d2e6a1b903"
down_revision: Union[str, Sequence[str], None] = "134311a92a89"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "events",
        sa.Column(
            "handling_status",
            sa.Text(),
            server_default=sa.text("'new'"),
            nullable=False,
        ),
    )
    op.add_column(
        "events", sa.Column("handled_by_user_id", sa.BigInteger(), nullable=True)
    )
    op.add_column(
        "events", sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("events", sa.Column("handling_note", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_events_handling_status_allowed"),
        "events",
        "handling_status IN ('new', 'acknowledged', 'resolved', 'dismissed')",
    )
    op.create_check_constraint(
        op.f("ck_events_handling_actor_time_consistent"),
        "events",
        "(handling_status = 'new' AND handled_by_user_id IS NULL AND handled_at IS NULL) OR "
        "(handling_status <> 'new' AND handled_by_user_id IS NOT NULL AND handled_at IS NOT NULL)",
    )
    op.create_foreign_key(
        op.f("fk_events_handled_by_user_id_users"),
        "events",
        "users",
        ["handled_by_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_events_handling_status_updated_at",
        "events",
        ["handling_status", sa.literal_column("updated_at DESC")],
        unique=False,
    )
    op.create_table(
        "event_handling_transitions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("event_id", sa.BigInteger(), nullable=False),
        sa.Column("from_status", sa.Text(), nullable=False),
        sa.Column("to_status", sa.Text(), nullable=False),
        sa.Column("handled_by_user_id", sa.BigInteger(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "from_status IN ('new', 'acknowledged', 'resolved', 'dismissed')",
            name=op.f("ck_event_handling_transitions_from_status_allowed"),
        ),
        sa.CheckConstraint(
            "to_status IN ('acknowledged', 'resolved', 'dismissed')",
            name=op.f("ck_event_handling_transitions_to_status_allowed"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
            name=op.f("fk_event_handling_transitions_event_id_events"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["handled_by_user_id"],
            ["users.id"],
            name=op.f("fk_event_handling_transitions_handled_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event_handling_transitions")),
    )
    op.create_index(
        "ix_event_handling_transitions_event_id",
        "event_handling_transitions",
        ["event_id"],
        unique=False,
    )
    op.create_index(
        "ix_event_handling_transitions_handled_by_user_id",
        "event_handling_transitions",
        ["handled_by_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_event_handling_transitions_event_id_occurred_at",
        "event_handling_transitions",
        ["event_id", "occurred_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_event_handling_transitions_event_id_occurred_at",
        table_name="event_handling_transitions",
    )
    op.drop_index(
        "ix_event_handling_transitions_handled_by_user_id",
        table_name="event_handling_transitions",
    )
    op.drop_index(
        "ix_event_handling_transitions_event_id",
        table_name="event_handling_transitions",
    )
    op.drop_table("event_handling_transitions")
    op.drop_index("ix_events_handling_status_updated_at", table_name="events")
    op.drop_constraint(
        op.f("fk_events_handled_by_user_id_users"), "events", type_="foreignkey"
    )
    op.drop_constraint(
        op.f("ck_events_handling_actor_time_consistent"), "events", type_="check"
    )
    op.drop_constraint(
        op.f("ck_events_handling_status_allowed"), "events", type_="check"
    )
    op.drop_column("events", "handling_note")
    op.drop_column("events", "handled_at")
    op.drop_column("events", "handled_by_user_id")
    op.drop_column("events", "handling_status")
