"""Rehearse history reset on a new isolated clone, never on a deployment DB."""
from datetime import UTC, datetime
import json
import re
from uuid import uuid4

from reset_alert_history import (
    ARCHIVE_SCRIPT, HISTORY, PROTECTED, ROOT, TEST_POSTGRES, fingerprint,
    require, run, sql, truncate_statement, validate_references, write,
)


BASE = "fa26ai42_ia4_clone_474e782eb98d4364a392fae7f1973202"
TEST_REDIS = "fa26ai42-task65a-redis"


def main():
    identifier = uuid4().hex
    database = "fa26ai42_history_rehearsal_" + identifier
    require(bool(re.fullmatch(r"fa26ai42_history_rehearsal_[a-f0-9]{32}", database)), "Clone name guard")
    folder = ROOT / "backend/.runtime/individual-alerts-history-rehearsal" / identifier
    folder.mkdir(parents=True, exist_ok=False)
    archive = run(["docker", "exec", TEST_POSTGRES, "pg_dump", "-U", "fa26ai42_test", "-d", BASE,
                   "-Fc", "--no-owner", "--no-acl"])
    (folder / "source-clone-private.dump").write_bytes(archive)
    run(["docker", "exec", TEST_POSTGRES, "createdb", "-U", "fa26ai42_test", "--template=template0", database])
    run(["docker", "exec", "-i", TEST_POSTGRES, "pg_restore", "-U", "fa26ai42_test", "-d", database,
         "--no-owner", "--no-acl", "--exit-on-error", "--single-transaction"], data=archive)
    options = {"database": database, "user": "fa26ai42_test"}
    original = fingerprint(TEST_POSTGRES, **options)
    sequences_sql = "SELECT json_agg(s ORDER BY sequencename) FROM (SELECT sequencename,last_value FROM pg_sequences WHERE schemaname='public') s"
    before_sequences = sql(TEST_POSTGRES, sequences_sql, **options)
    validate_references(TEST_POSTGRES, **options)
    sql(TEST_POSTGRES, truncate_statement(), **options)
    after = fingerprint(TEST_POSTGRES, **options)
    require(all(after[name]["rows"] == 0 for name in HISTORY), "History retained rows")
    require(all(after[name] == original[name] for name in PROTECTED), "Protected data changed")
    require(sql(TEST_POSTGRES, sequences_sql, **options) == before_sequences, "Integer sequence changed")

    def redis(*arguments):
        return run(["docker", "exec", TEST_REDIS, "redis-cli", "-n", "14", "--raw", *arguments]).decode().strip()
    stream = "history-reset-rehearsal:" + identifier + ":stream"
    prefix = "history-reset-rehearsal:" + identifier + ":archive:"
    redis("XADD", stream, "*", "payload", "synthetic-reset-test")
    redis("XGROUP", "CREATE", stream, "synthetic-test", "0")
    redis("XREADGROUP", "GROUP", "synthetic-test", "consumer", "COUNT", "1", "STREAMS", stream, ">")
    group_before = redis("XINFO", "GROUPS", stream)
    require(redis("EVAL", ARCHIVE_SCRIPT, "1", stream, prefix) == "1", "Archive Lua failed")
    require(redis("EXISTS", stream) == "0" and redis("XLEN", prefix + stream) == "1", "Redis boundary not rotated")
    require(redis("XINFO", "GROUPS", prefix + stream) == group_before, "Redis consumer pending state changed")
    require(redis("EVAL", ARCHIVE_SCRIPT, "1", stream, prefix) == "0", "Archive retry was not idempotent")
    redis("SET", stream, "new-session")
    require("Archive key collision" in redis("EVAL", ARCHIVE_SCRIPT, "1", stream, prefix), "Archive collision not rejected")
    require(redis("GET", stream) == "new-session", "Collision modified the new-session key")
    result = {"status": "passed", "checked_at": datetime.now(UTC).isoformat(), "clone_database": database,
              "base_database": BASE, "before": original, "after": after, "protected_tables_preserved": True,
              "sequences_preserved": True, "history_rows_removed": sum(original[name]["rows"] for name in HISTORY),
              "redis_test_database": 14, "redis_stream_group_pending_preserved": True,
              "redis_idempotent": True, "redis_collision_guard": True,
              "source_deployments_mutated": False, "physical_files_deleted": 0}
    write(folder / "result.json", result)
    print("PASS isolated PostgreSQL/Redis history-reset rehearsal: " + str(folder / "result.json"))
    print("Removed clone history rows: " + str(result["history_rows_removed"]))


if __name__ == "__main__":
    main()
