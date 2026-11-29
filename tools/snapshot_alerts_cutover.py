"""Create and restore-verify a fresh backup ONLY after source writers are stopped."""
from datetime import UTC, datetime
import json
import uuid

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from prepare_alerts_rollout import ROOT, TEST, docker, write_backup, create_and_restore, table_shapes, fingerprint


def main():
    folder = __import__("pathlib").Path((ROOT/"infra/.runtime/alerts-cutover/current.txt").read_text().strip())
    manifest = json.loads((folder/"approved-release.json").read_text())
    assert manifest["choice"] == "keep_media" and manifest["approval_received"]
    services = ["backend","frontend","event-consumer","config-exporter","alert-worker","ai-worker"]
    states = json.loads(docker("inspect",*[f"fa26ai42-wall-preview-{name}-1" for name in services]))
    assert not any(state["State"]["Running"] for state in states), "Source services must be stopped"
    groups = json.loads(docker("exec","fa26ai42-wall-preview-redis-1","redis-cli","--json","XINFO","GROUPS","security-events-v1"))
    assert all(item["pending"] == 0 and item.get("lag") == 0 for item in groups), "Consumer not drained"
    backup = write_backup(folder/"source-private.dump")
    archive = f"/tmp/alerts-cutover-{manifest['run_id']}.dump"
    docker("cp",str(folder/"source-private.dump"),TEST+":"+archive)
    name = "fa26ai42_rollout_restore_"+datetime.now(UTC).strftime("%Y%m%d%H%M%S")+"_"+uuid.uuid4().hex[:8]
    create_and_restore(name,archive)
    password = docker("exec",TEST,"printenv","POSTGRES_PASSWORD")
    engine = create_engine(URL.create("postgresql+psycopg",username="fa26ai42_test",password=password,host="127.0.0.1",port=55432,database=name))
    try:
        shapes = table_shapes(engine)
        rows = fingerprint(engine,shapes)
        with engine.connect() as connection:
            revision = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
    finally:
        engine.dispose()
    assert revision == "76ad87b294e0"
    approval = {"run_id":manifest["run_id"],"project":manifest["project"],"choice":manifest["choice"],
                "writers_quiesced":True,"independent_restore_verified":True,"backup":backup,
                "restored_database":name,"source_revision":revision,"shapes":shapes,"original_rows":rows}
    (folder/"backup-verified.json").write_text(json.dumps(approval,indent=2),encoding="utf-8")
    print(json.dumps({"backup_verified":True,"archive_bytes":backup["bytes"],"sha256":backup["sha256"],
                      "events":rows["events"]["rows"],"restore_database":name}))


if __name__ == "__main__":
    main()
