"""Back up and reset approved alert history in the two fixed local deployments.

The caller controls maintenance and deployment. This tool never stops/starts a
service, deletes a file/volume, changes a setting or resets an integer sequence.
Run snapshot, inspect its receipt, then reset while application services remain
stopped. Failures leave the deployment stopped for investigation.
"""

from __future__ import annotations

import argparse
import base64
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "infra/.runtime/individual-alerts-history-reset"
TARGETS = {"main": ("fa26ai42-wall-preview", "18082"),
           "trial": ("fa26ai42-rule-check-6c3442cd07", "60381")}
TEST_POSTGRES = "fa26ai42-task65a-postgres"
HISTORY = frozenset({"events", "event_transitions", "event_handling_transitions",
                     "event_groups", "event_group_handling_operations", "event_evidence",
                     "behavior_occurrences", "behavior_handling_transitions", "alert_deliveries"})
PROTECTED = frozenset({"users", "cameras", "rois", "config_revisions", "alert_channels", "alembic_version"})
APP_SERVICES = ("ai-worker", "event-consumer", "config-exporter", "alert-worker", "backend", "frontend")
STREAMS = {"security-events-v1", "security-events-v1:behavior-transition", "dashboard-event-updates-v1"}
ARCHIVE_SCRIPT = """for i=1,#KEYS do
  if redis.call('EXISTS',KEYS[i])==1 and redis.call('EXISTS',ARGV[1]..KEYS[i])==1 then
    return redis.error_reply('Archive key collision') end end
  local count=0
  for i=1,#KEYS do if redis.call('EXISTS',KEYS[i])==1 then
    redis.call('RENAME',KEYS[i],ARGV[1]..KEYS[i]); redis.call('PERSIST',ARGV[1]..KEYS[i]); count=count+1 end end
  return count"""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(arguments, *, data=None):
    result = subprocess.run([str(part) for part in arguments], input=data, capture_output=True)
    # Never echo full arguments, SQL, environment or provider configuration.
    require(result.returncode == 0, f"Command failed: {arguments[0]} {arguments[1]}; no services resumed")
    return result.stdout


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run_directory(value):
    require(bool(re.fullmatch(r"[a-f0-9]{32}", value)), "Invalid run identifier")
    directory = (PARENT / value).resolve()
    require(directory.parent == PARENT.resolve(), "Run escaped reset directory")
    return directory


def inspect(container, *, optional=False):
    result = subprocess.run(["docker", "inspect", container], capture_output=True)
    if result.returncode:
        require(optional, "Required fixed container missing: " + container)
        return None
    values = json.loads(result.stdout)
    require(len(values) == 1 and values[0]["Name"] == "/" + container, "Container identity differs")
    return values[0]


def inventory(target, *, idle=False):
    require(target in TARGETS, "Unapproved deployment target")
    project, port = TARGETS[target]
    state = {}
    for service in (*APP_SERVICES, "postgres", "redis"):
        container = project + "-" + service + "-1"
        value = inspect(container, optional=target == "trial" and service == "alert-worker")
        if value is None:
            continue
        require(value["Config"]["Labels"].get("com.docker.compose.project") == project,
                "Compose project guard failed")
        if idle and service in APP_SERVICES:
            require(not value["State"]["Running"] and not value["State"]["Restarting"],
                    "Application service must be stopped before snapshot/reset: " + service)
        if service in {"postgres", "redis"}:
            require(value["State"]["Running"], "Storage service must remain running")
        if service == "frontend":
            ports = value["HostConfig"]["PortBindings"].get("8080/tcp", [])
            require(any(row["HostPort"] == port and row["HostIp"] == "127.0.0.1" for row in ports),
                    "Frontend port guard failed")
        state[service] = {"id": value["Id"], "image": value["Image"],
                          "running": value["State"]["Running"],
                          "mounts": [{"type": item["Type"], "source": item["Source"],
                                      "target": item["Destination"]} for item in sorted(value["Mounts"], key=lambda row: row["Destination"])]}
    return state


def sql(container, statement, *, database="fa26ai42", user="fa26ai42"):
    return run(["docker", "exec", container, "psql", "-X", "-U", user, "-d", database,
                "-v", "ON_ERROR_STOP=1", "-qAtc", "SET TIME ZONE 'UTC'; " + statement]).decode().strip()


def table_names(container, **options):
    return set(sql(container, "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename",
                   **options).splitlines())


def fingerprint(container, **options):
    require(table_names(container, **options) == HISTORY | PROTECTED,
            "Unexpected public tables; reset whitelist requires review")
    data = {}
    for table in sorted(HISTORY | PROTECTED):
        value = sql(container, f"""SELECT json_build_object('rows',count(*),'md5',
            md5(coalesce(string_agg(digest,'' ORDER BY digest),''))) FROM
            (SELECT md5(row_to_json(r)::text) digest FROM public.\"{table}\" r) rows""", **options)
        data[table] = json.loads(value)
    return data


def validate_references(container, **options):
    pairs = json.loads(sql(container, """SELECT coalesce(json_agg(json_build_array(source.relname,target.relname)), '[]')
        FROM pg_constraint c JOIN pg_class source ON source.oid=c.conrelid
        JOIN pg_class target ON target.oid=c.confrelid JOIN pg_namespace n ON n.oid=target.relnamespace
        WHERE c.contype='f' AND n.nspname='public'""", **options))
    require(all(source in HISTORY for source, target in pairs if target in HISTORY),
            "A non-history table references alert history; reset refused")


def redis_keys(container):
    keys = run(["docker", "exec", container, "redis-cli", "--raw", "--scan"]).decode().splitlines()
    return sorted(key for key in keys if key in STREAMS or re.fullmatch(r"live-frame-v1(?:-v2)?:[a-f0-9-]{36}", key))


def snapshot(target):
    state = inventory(target, idle=True)
    project = TARGETS[target][0]
    postgres, redis = project + "-postgres-1", project + "-redis-1"
    validate_references(postgres)
    before = fingerprint(postgres)
    identifier = uuid4().hex
    directory = run_directory(identifier)
    directory.mkdir(parents=True, exist_ok=False)
    archive = run(["docker", "exec", postgres, "pg_dump", "-U", "fa26ai42", "-d", "fa26ai42",
                   "-Fc", "--no-owner", "--no-acl"])
    require(archive.startswith(b"PGDMP"), "Not a custom PostgreSQL archive")
    (directory / "database-private.dump").write_bytes(archive)
    run(["docker", "exec", "-i", TEST_POSTGRES, "pg_restore", "--list"], data=archive)
    restore = "fa26ai42_history_restore_" + identifier
    run(["docker", "exec", TEST_POSTGRES, "createdb", "-U", "fa26ai42_test", "--template=template0", restore])
    run(["docker", "exec", "-i", TEST_POSTGRES, "pg_restore", "-U", "fa26ai42_test", "-d", restore,
         "--no-owner", "--no-acl", "--exit-on-error", "--single-transaction"], data=archive)
    restored = fingerprint(TEST_POSTGRES, database=restore, user="fa26ai42_test")
    require(restored == before, "Restored database fingerprint differs")
    redis_snapshot = {}
    for key in redis_keys(redis):
        dumped = run(["docker", "exec", redis, "redis-cli", "--raw", "DUMP", key])
        require(dumped.endswith(b"\n"), "Unexpected Redis binary output")
        redis_snapshot[key] = base64.b64encode(dumped[:-1]).decode("ascii")
    write(directory / "redis-private.json", redis_snapshot)
    require(fingerprint(postgres) == before and inventory(target, idle=True) == state,
            "Source changed while backup was verified")
    manifest = {"run": identifier, "target": target, "project": project, "created_at": datetime.now(UTC).isoformat(),
                "state": "snapshotted", "inventory": state, "database_fingerprints": before,
                "backup_sha256": sha256(archive).hexdigest(), "backup_bytes": len(archive),
                "restore_database": restore, "restore_verified": True, "redis_keys": sorted(redis_snapshot),
                "redis_snapshot_sha256": sha256((directory / "redis-private.json").read_bytes()).hexdigest(),
                "physical_files_deleted": 0, "settings_changed": False}
    write(directory / "manifest.json", manifest)
    print("PASS fresh backup and restore verified: " + str(directory / "manifest.json"))
    return manifest


def truncate_statement():
    # RESTRICT is intentional: a new foreign key must fail closed, never cascade
    # into camera/config/account tables. Keep sequences to avoid reusing refs.
    names = ", ".join('public."' + name + '"' for name in sorted(HISTORY))
    return "BEGIN; SET LOCAL lock_timeout='10s'; TRUNCATE TABLE " + names + " CONTINUE IDENTITY RESTRICT; COMMIT;"


def validate_reset_state(current, original):
    require(all(current[name] == original[name] for name in PROTECTED), "Protected settings/accounts changed")
    require(current == original or all(current[name]["rows"] == 0 for name in HISTORY),
            "History changed after snapshot; create a new fresh backup")


def reset(target, identifier):
    directory = run_directory(identifier)
    manifest = read(directory / "manifest.json")
    require(manifest["target"] == target and manifest["run"] == identifier and manifest["restore_verified"],
            "Snapshot belongs to a different target or lacks restore proof")
    require(manifest["state"] in {"snapshotted", "database_reset", "completed"}, "Invalid reset state")
    archive = (directory / "database-private.dump").read_bytes()
    require(sha256(archive).hexdigest() == manifest["backup_sha256"], "Verified database archive changed")
    require(sha256((directory / "redis-private.json").read_bytes()).hexdigest() == manifest["redis_snapshot_sha256"],
            "Verified Redis snapshot changed")
    require(inventory(target, idle=True) == manifest["inventory"], "Service/storage inventory drift after snapshot")
    project = TARGETS[target][0]
    postgres, redis = project + "-postgres-1", project + "-redis-1"
    before = fingerprint(postgres)
    validate_reset_state(before, manifest["database_fingerprints"])
    if manifest["state"] == "completed":
        require(all(before[name]["rows"] == 0 for name in HISTORY), "New history exists; completed reset not repeated")
        print("PASS reset was already completed; no repeated mutation")
        return manifest
    validate_references(postgres)
    require(set(redis_keys(redis)).issubset(set(manifest["redis_keys"])), "New Redis history appeared after backup")
    sql(postgres, truncate_statement())
    current = fingerprint(postgres)
    require(all(current[name]["rows"] == 0 for name in HISTORY), "History is not empty after reset")
    require(all(current[name] == manifest["database_fingerprints"][name] for name in PROTECTED),
            "Protected data changed during reset")
    manifest["state"] = "database_reset"
    write(directory / "manifest.json", manifest)
    # One Lua transaction preserves stream entries and consumer pending state in
    # archival keys. Producers/consumers restart on new keys and new sessions.
    keys = manifest["redis_keys"]
    prefix = "history-reset:" + identifier + ":"
    renamed = run(["docker", "exec", redis, "redis-cli", "--raw", "EVAL", ARCHIVE_SCRIPT, str(len(keys)), *keys, prefix])
    require(not redis_keys(redis), "Old active Redis history keys remain")
    manifest.update(state="completed", reset_at=datetime.now(UTC).isoformat(), after_fingerprints=current,
                    redis_archive_prefix=prefix, redis_keys_renamed=int(renamed.decode().strip()))
    write(directory / "manifest.json", manifest)
    print("PASS history reset; settings/media kept, services remain stopped: " + str(directory / "manifest.json"))
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("inspect", "snapshot", "reset"))
    parser.add_argument("--target", choices=tuple(TARGETS), required=True)
    parser.add_argument("--run", help="32-character identifier printed by snapshot")
    parser.add_argument("--approved-history-reset", action="store_true")
    args = parser.parse_args()
    if args.phase == "inspect":
        print(json.dumps(inventory(args.target), indent=2))
        return
    require(args.approved_history_reset, "Explicit approved-history-reset flag required")
    if args.phase == "snapshot":
        require(args.run is None, "Snapshot creates a unique run; --run is not allowed")
        snapshot(args.target)
    else:
        require(args.run is not None, "Reset requires the verified snapshot run")
        reset(args.target, args.run)


if __name__ == "__main__":
    main()
