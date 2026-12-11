"""Add system_rule and behavior_only ROI scope for per-camera detection policies.

Existing user ROIs, events, alerts, audits and revisions remain untouched.
"""
from alembic import op
import sqlalchemy as sa

revision = "g17e20261130"
down_revision = "f16e20261129"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("rois", sa.Column("system_rule", sa.Text(), nullable=True))
    op.drop_constraint(op.f("ck_rois_rule_type_allowed"), "rois", type_="check")
    op.drop_constraint(op.f("ck_rois_rule_groups_consistent"), "rois", type_="check")
    op.create_check_constraint(
        op.f("ck_rois_rule_type_allowed"),
        "rois",
        "rule_type IN ('intrusion', 'restricted', 'loitering', 'behavior_only')",
    )
    op.create_check_constraint(
        op.f("ck_rois_system_rule_allowed"),
        "rois",
        "system_rule IS NULL OR system_rule IN ('intrusion', 'restricted', 'loitering', 'person_near_moto')",
    )
    op.create_check_constraint(
        op.f("ck_rois_system_rule_type_consistent"),
        "rois",
        "system_rule IS NULL OR "
        "(system_rule IN ('intrusion', 'restricted', 'loitering') AND rule_type = system_rule) OR "
        "(system_rule = 'person_near_moto' AND rule_type = 'behavior_only')",
    )
    op.create_check_constraint(
        op.f("ck_rois_rule_groups_consistent"),
        "rois",
        "(rule_type = 'intrusion' AND jsonb_array_length(groups_watched) > 0 AND jsonb_array_length(groups_forbidden) = 0) OR "
        "(rule_type = 'restricted' AND jsonb_array_length(groups_forbidden) > 0) OR "
        "(rule_type = 'loitering' AND jsonb_array_length(groups_watched) > 0 AND rule_parameters ? 'dwell_seconds') OR "
        "(rule_type = 'behavior_only' AND system_rule = 'person_near_moto' "
        "AND jsonb_array_length(groups_watched) = 0 AND jsonb_array_length(groups_forbidden) = 0)",
    )
    op.create_index(
        "uq_rois_camera_system_rule",
        "rois",
        ["camera_id", "system_rule"],
        unique=True,
        postgresql_where=sa.text("system_rule IS NOT NULL AND deleted_at IS NULL"),
    )


def downgrade():
    op.execute("LOCK TABLE rois, config_revisions IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM rois WHERE rule_type = 'behavior_only' OR system_rule IS NOT NULL)
           OR EXISTS (SELECT 1 FROM config_revisions WHERE config_version = '3.1.0' OR config ? 'detection') THEN
            RAISE EXCEPTION 'Cannot downgrade while system detection ROIs or config 3.1.0 revisions exist';
        END IF;
    END $$;""")
    op.drop_index("uq_rois_camera_system_rule", table_name="rois")
    op.drop_constraint(op.f("ck_rois_rule_groups_consistent"), "rois", type_="check")
    op.drop_constraint(op.f("ck_rois_system_rule_type_consistent"), "rois", type_="check")
    op.drop_constraint(op.f("ck_rois_system_rule_allowed"), "rois", type_="check")
    op.drop_constraint(op.f("ck_rois_rule_type_allowed"), "rois", type_="check")
    op.create_check_constraint(
        op.f("ck_rois_rule_type_allowed"),
        "rois",
        "rule_type IN ('intrusion', 'restricted', 'loitering')",
    )
    op.create_check_constraint(
        op.f("ck_rois_rule_groups_consistent"),
        "rois",
        "(rule_type = 'intrusion' AND jsonb_array_length(groups_watched) > 0 AND jsonb_array_length(groups_forbidden) = 0) OR "
        "(rule_type = 'restricted' AND jsonb_array_length(groups_forbidden) > 0) OR "
        "(rule_type = 'loitering' AND jsonb_array_length(groups_watched) > 0 AND rule_parameters ? 'dwell_seconds')",
    )
    op.drop_column("rois", "system_rule")

