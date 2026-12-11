"""allow alert test deliveries without an event

Revision ID: 76ad87b294e0
Revises: f4d2e6a1b903
"""

import sqlalchemy as sa
from alembic import op


revision = "76ad87b294e0"
down_revision = "f4d2e6a1b903"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("alert_deliveries", "event_id", existing_type=sa.BigInteger(), nullable=True)


def downgrade() -> None:
    op.execute("LOCK TABLE alert_deliveries IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM alert_deliveries WHERE event_id IS NULL) THEN
                RAISE EXCEPTION 'Cannot downgrade while alert test deliveries exist';
            END IF;
        END $$;
    """)
    op.alter_column("alert_deliveries", "event_id", existing_type=sa.BigInteger(), nullable=False)
