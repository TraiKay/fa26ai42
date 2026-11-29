"""Approved cutover schema operation. Requires a verified fresh backup and explicit guards.

Run only inside the pinned candidate image in the source PostgreSQL network namespace.
Default is help; no production URL/password is accepted in argv.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def validate_approval(environment, approval):
    expected = {"APP_ENV":"production","DATABASE_HOST":"127.0.0.1","DATABASE_PORT":"5432",
                "DATABASE_NAME":"fa26ai42","DATABASE_USER":"fa26ai42","ALERTS_WRITE_APPROVED":"keep_media"}
    if any(environment.get(key) != value for key,value in expected.items()):
        raise ValueError("Source target or explicit approval does not match")
    if (approval.get("project") != "fa26ai42-wall-preview" or approval.get("choice") != "keep_media"
            or not approval.get("writers_quiesced") or not approval.get("independent_restore_verified")
            or not re.fullmatch(r"\d{14}[a-f0-9]{8}",approval.get("run_id",""))):
        raise ValueError("Verified backup/cutover manifest required")


def validate_source_counts(baseline, actual):
    if {table:state["rows"] for table,state in baseline.items()} != actual:
        raise ValueError("Rows added/removed after the quiesced backup")


def apply(folder):
    from sqlalchemy import create_engine, select, text
    from sqlalchemy.orm import Session
    from fa26ai42_backend.config_conversion import plan_conversion, apply_conversion
    from fa26ai42_backend.event_groups import backfill_groups
    from fa26ai42_backend.models import User
    from fa26ai42_backend.settings import Settings
    from prepare_alerts_rollout import fingerprint
    approval = json.loads((folder/"backup-verified.json").read_text())
    validate_approval(os.environ,approval)
    archive = folder/"source-private.dump"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != approval["backup"]["sha256"]:
        raise ValueError("Fresh backup checksum mismatch")
    settings = Settings(_env_file=None)
    engine = create_engine(settings.database_url)
    shapes, baseline = approval["shapes"],approval["original_rows"]
    try:
        with engine.connect() as connection:
            if connection.execute(text("SELECT current_database()")).scalar() != "fa26ai42":
                raise ValueError("Unexpected source database")
            revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        if revision not in {"76ad87b294e0","a13e20261125"} or fingerprint(engine,shapes) != baseline:
            raise ValueError("Source differs from the verified quiesced backup")
        with engine.connect() as connection:
            counts = {table:connection.exec_driver_sql(f'SELECT count(*) FROM "{table}"').scalar() for table in shapes}
        validate_source_counts(baseline,counts)
        child_env = {**os.environ,"DATABASE_URL":settings.database_url}
        with (folder/"source-migration-private.log").open("a",encoding="utf-8") as log:
            subprocess.run([sys.executable,"-m","alembic","-c","alembic.ini","upgrade","head"],env=child_env,stdout=log,stderr=log,check=True)
            subprocess.run([sys.executable,"scripts/bootstrap_admin.py"],env=child_env,stdout=log,stderr=log,check=True)
            subprocess.run([sys.executable,"-m","alembic","-c","alembic.ini","check"],env=child_env,stdout=log,stderr=log,check=True)
        with Session(engine) as session:
            dry = backfill_groups(session)
            assigned = backfill_groups(session,dry_run=False)
            repeated = backfill_groups(session,dry_run=False)
        with Session(engine) as session:
            plan = plan_conversion(session)
            public_plan = {"plan_checksum":plan["plan_checksum"],"blockers":plan["blockers"],"item_count":len(plan["items"])}
            (folder/"source-config-plan.json").write_text(json.dumps(public_plan,indent=2),encoding="utf-8")
            if plan["blockers"]:
                raise ValueError("Configuration blockers; do not resume writers")
            actor = session.scalar(select(User).where(User.role == "admin",User.is_active.is_(True),User.deleted_at.is_(None)).order_by(User.id))
            converted = apply_conversion(session,actor.id,plan["plan_checksum"])
            session.commit()
        if fingerprint(engine,shapes) != baseline or repeated["assigned_event_count"]:
            raise ValueError("Original-row preservation/idempotency check failed")
        with engine.connect() as connection:
            revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
            missing = connection.execute(text("SELECT count(*) FROM events WHERE group_id IS NULL")).scalar()
            groups = connection.execute(text("SELECT count(*) FROM event_groups WHERE merged_into_id IS NULL")).scalar()
        if revision != "a13e20261125" or missing:
            raise ValueError("Schema/backfill incomplete")
        report = {"status":"source_schema_applied_original_data_preserved","revision":revision,"backfill_dry_run":dry,
                  "backfill_applied":assigned,"backfill_repeated":repeated,"group_count":groups,"ungrouped":missing,
                  "converted_revisions":converted,"config_plan_checksum":plan["plan_checksum"],
                  "original_fingerprints_preserved":True,"writers_not_resumed_by_this_tool":True}
        (folder/"source-schema-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        print(json.dumps(report))
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply-approved-source",action="store_true")
    args = parser.parse_args()
    if not args.apply_approved_source:
        parser.print_help()
        return 0
    apply(Path("/cutover"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
