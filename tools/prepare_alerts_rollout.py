"""Back up the fixed 18082 DB; rehearse ONLY in newly created test databases.

No source migration, service restart, cleanup, image build or external sender exists here.
Private archives contain user records; only sanitized aggregate reports may be shared.
"""
from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "fa26ai42-wall-preview-postgres-1"
TEST = "fa26ai42-task65a-postgres"
TABLES = ("users", "cameras", "rois", "events", "event_transitions", "event_handling_transitions", "alert_channels", "alert_deliveries", "config_revisions")


def validate_clone_name(name: str) -> str:
    if not re.fullmatch(r"fa26ai42_rollout_(clone|restore)_\d{14}_[0-9a-f]{8}", name):
        raise ValueError("Only generated rollout test databases are permitted")
    return name


def write_backup(path: Path) -> dict:
    with path.open("xb") as target:
        subprocess.run(["docker", "exec", SOURCE, "pg_dump", "--host=/var/run/postgresql", "--port=5432", "-U", "fa26ai42", "-d", "fa26ai42", "--format=custom", "--no-owner", "--no-privileges", "--lock-wait-timeout=5000"], stdout=target, check=True)
    data = path.read_bytes()
    if not data.startswith(b"PGDMP"):
        raise ValueError("Invalid archive header; retain the file for review")
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def docker(*arguments: str) -> str:
    return subprocess.check_output(["docker", *arguments], text=True, stderr=subprocess.PIPE).strip()


def create_and_restore(name: str, container_archive: str) -> None:
    validate_clone_name(name)
    # createdb fails if it already exists. Never --clean, DROP, overwrite, or delete.
    docker("exec", TEST, "createdb", "-U", "fa26ai42_test", "--template=template0", name)
    docker("exec", TEST, "pg_restore", "-U", "fa26ai42_test", "--dbname", name, "--no-owner", "--no-privileges", "--exit-on-error", "--single-transaction", container_archive)


def table_shapes(engine) -> dict:
    from sqlalchemy import inspect
    inspector = inspect(engine)
    result = {}
    for table in TABLES:
        excluded = {"updated_at"} if table == "events" else {"is_active"} if table == "config_revisions" else set()
        columns = [column["name"] for column in inspector.get_columns(table) if column["name"] not in excluded]
        with engine.connect() as connection:
            maximum = connection.exec_driver_sql(f'SELECT max(id) FROM "{table}"').scalar()
        result[table] = {"columns": columns, "max_id": maximum, "excluded": sorted(excluded)}
    return result


def fingerprint(engine, shapes: dict) -> dict:
    from sqlalchemy import text
    result = {}
    for table, shape in shapes.items():
        quote = engine.dialect.identifier_preparer.quote
        columns = ",".join(quote(column) for column in shape["columns"])
        query = text(f'SELECT {columns} FROM "{table}" WHERE id <= :maximum ORDER BY id')
        digest, count = hashlib.sha256(), 0
        with engine.connect() as connection:
            for row in connection.execute(query, {"maximum": shape["max_id"]}).mappings():
                digest.update(json.dumps(dict(row), sort_keys=True, default=str, separators=(",", ":")).encode())
                digest.update(b"\n")
                count += 1
        result[table] = {"rows": count, "sha256": digest.hexdigest()}
    return result


def clone_api_check(engine, settings) -> dict:
    from fastapi.testclient import TestClient
    from sqlalchemy import select, text
    from fa26ai42_backend.db import create_session_factory
    from fa26ai42_backend.main import create_app
    from fa26ai42_backend.models import User
    from fa26ai42_backend.security import AccessTokenSubject, create_access_token
    factory = create_session_factory(engine)
    with factory() as session:
        actor = session.scalar(select(User).where(User.role == "admin", User.is_active.is_(True)).order_by(User.id))
        token = create_access_token(AccessTokenSubject(public_id=actor.public_id, username=actor.username, role=actor.role), settings)
        pending = session.scalar(text("SELECT count(*) FROM events WHERE handling_status IN ('new','acknowledged')"))
    app = create_app(settings=settings, engine=engine, session_factory=factory)
    with TestClient(app, headers={"Authorization": f"Bearer {token}"}) as client:
        def get(url):
            response = client.get("/api/v1" + url)
            response.raise_for_status()
            return response.json()
        counts = get("/events/counts")
        assert counts["pending"]["event_count"] == pending
        cursor, ids, group_count = None, set(), 0
        while True:
            page = get("/events/groups?chip=all&limit=50" + (f"&cursor={cursor}" if cursor else ""))
            for group in page["items"]:
                assert group["group_id"] not in ids
                ids.add(group["group_id"])
                detail = get(f"/events/groups/{group['group_id']}")
                assert detail["group_id"] == group["group_id"]
                first = get(f"/events/groups/{group['group_id']}/events?limit=50")
                assert first["items"]
            group_count += len(page["items"])
            cursor = page["next_cursor"]
            if not cursor:
                break
        effective = get("/config-revisions/effective?scope=global")
        cameras = get("/cameras")
    return {"group_count": group_count, "pending_event_count": pending, "camera_count": len(cameras),
            "levels": effective["effective_config"]["risk"]["levels_by_event_type"],
            "JWT_minted_for_existing_clone_admin_not_password_login": True, "read_metadata_only": True,
            "media_bodies_not_verified": True}


def rehearse(run_root: Path, run_id: str) -> dict:
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import URL
    from sqlalchemy.orm import Session
    from fa26ai42_backend.config_conversion import plan_conversion, apply_conversion
    from fa26ai42_backend.event_groups import backfill_groups
    from fa26ai42_backend.settings import Settings
    suffix = datetime.now(UTC).strftime("%Y%m%d%H%M%S") + "_" + uuid.uuid4().hex[:8]
    clone_name = validate_clone_name("fa26ai42_rollout_clone_" + suffix)
    restore_name = validate_clone_name("fa26ai42_rollout_restore_" + suffix)
    # Read test-container secret into memory; never print it or put it in argv/logs.
    password = docker("exec", TEST, "printenv", "POSTGRES_PASSWORD")
    archive = run_root / "source-private.dump"
    backup = write_backup(archive)
    print("PASS binary backup and SHA256", flush=True)
    container_archive = "/tmp/alerts-rollout-" + run_id + ".dump"
    docker("cp", str(archive), TEST + ":" + container_archive)
    create_and_restore(clone_name, container_archive)
    clone_url = URL.create("postgresql+psycopg", username="fa26ai42_test", password=password, host="127.0.0.1", port=55432, database=clone_name)
    engine = create_engine(clone_url)
    try:
        shapes = table_shapes(engine)
        before = fingerprint(engine, shapes)
        with engine.connect() as connection:
            old_revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        if old_revision not in {"76ad87b294e0", "a13e20261125"}:
            raise ValueError("Unexpected source revision; review before rehearsal")
        child_env = {**os.environ, "DATABASE_URL": clone_url.render_as_string(hide_password=False)}
        with (run_root / "migration-private.log").open("w", encoding="utf-8") as log:
            for arguments in (["upgrade", "head"], ["check"]):
                subprocess.run([sys.executable, "-m", "alembic", "-c", "alembic.ini", *arguments], cwd=ROOT / "backend", env=child_env, stdout=log, stderr=log, check=True)
        with Session(engine) as session:
            dry_run = backfill_groups(session)
            applied = backfill_groups(session, dry_run=False)
            repeated = backfill_groups(session, dry_run=False)
        with Session(engine) as session:
            plan = plan_conversion(session)
            if plan["blockers"]:
                raise ValueError("Configuration conversion blockers; review private clone")
            actor_id = session.scalar(text("SELECT id FROM users WHERE role='admin' AND is_active ORDER BY id LIMIT 1"))
            converted = apply_conversion(session, actor_id, plan["plan_checksum"])
            session.commit()
        after = fingerprint(engine, shapes)
        if before != after or repeated["assigned_event_count"] != 0:
            raise ValueError("Original data fingerprint or backfill idempotency mismatch")
        with engine.connect() as connection:
            new_revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
            ungrouped = connection.execute(text("SELECT count(*) FROM events WHERE group_id IS NULL")).scalar()
        if new_revision != "a13e20261125" or ungrouped:
            raise ValueError("Migration/backfill not complete")
        settings = Settings(_env_file=None, app_env="test", database_host="127.0.0.1", database_port=55432,
                            database_name=clone_name, database_user="fa26ai42_test", database_password=password,
                            redis_host="127.0.0.1", redis_port=56379, redis_database=12,
                            redis_dashboard_event_stream=f"rollout:{run_id}:events", redis_live_frame_prefix=f"rollout:{run_id}:live",
                            media_root=run_root / "empty-test-media", jwt_secret=secrets.token_urlsafe(32))
        api = clone_api_check(engine, settings)
        print("PASS clone migration, grouping, configuration and API metadata", flush=True)
    finally:
        engine.dispose()
    # A second new DB proves the archive restores independently to its original schema.
    create_and_restore(restore_name, container_archive)
    restore_engine = create_engine(clone_url.set(database=restore_name))
    try:
        restored = fingerprint(restore_engine, shapes)
        with restore_engine.connect() as connection:
            restored_revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        if restored != before or restored_revision != old_revision:
            raise ValueError("Independent restore verification failed")
    finally:
        restore_engine.dispose()
    print("PASS independent restore; original row fingerprints agree", flush=True)
    return {"status": "rehearsal_passed_source_untouched", "source_container": SOURCE, "test_container": TEST,
            "clone_database": clone_name, "restore_database": restore_name, "backup": backup,
            "private_archive": str(archive), "old_revision": old_revision, "new_revision": new_revision,
            "original_rows": before, "original_data_preserved": True, "fingerprint_exclusions": {k:v["excluded"] for k,v in shapes.items() if v["excluded"]},
            "backfill_dry_run": dry_run, "backfill_applied": applied, "backfill_repeated": repeated,
            "config_conversion_count": converted, "config_plan_checksum": plan["plan_checksum"], "API": api,
            "independent_restore_verified": True, "services_restarted": False, "images_built": False,
            "source_writers_paused": False, "full_media_backup": False, "artifacts_and_clones_retained": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rehearse", action="store_true", help="Create backup and NEW test clones; never migrate source")
    args = parser.parse_args()
    if not args.rehearse:
        parser.print_help()
        return 0
    run_id = datetime.now(UTC).strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:8]
    run_root = ROOT / "infra" / ".runtime" / "alerts-rollout" / run_id
    run_root.mkdir(parents=True, exist_ok=False)
    try:
        report = rehearse(run_root, run_id)
        (run_root / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        (run_root.parent / "current.txt").write_text(str(run_root), encoding="utf-8")
    except Exception as error:
        (run_root / "failure.json").write_text(json.dumps({"status":"failed", "error_type":type(error).__name__}), encoding="utf-8")
        if isinstance(error, subprocess.CalledProcessError) and error.stderr:
            (run_root / "command-private.stderr").write_text(error.stderr, encoding="utf-8")
        print(f"Rehearsal stopped ({type(error).__name__}); private artifacts retained: {run_root}", file=sys.stderr)
        return 1
    print(f"PASS rehearsal report: {run_root / 'report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
