"""Guard regression for the user-approved history reset maintenance tool."""
import importlib.util
from pathlib import Path

import pytest

MODULE = Path(__file__).resolve().parents[1] / "reset_alert_history.py"
spec = importlib.util.spec_from_file_location("reset_alert_history", MODULE)
reset = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reset)


def baseline():
    return {table: {"rows": 2, "md5": "original"} for table in reset.HISTORY | reset.PROTECTED}


@pytest.mark.parametrize("name", ["", "..", "main", "../" + "a" * 32, "a" * 31, "G" * 32])
def test_run_directory_rejects_untrusted_paths(name):
    with pytest.raises(RuntimeError, match="Invalid run"):
        reset.run_directory(name)


def test_run_directory_stays_under_workspace():
    assert reset.run_directory("a" * 32).parent == reset.PARENT.resolve()


def test_history_truncate_cannot_cascade_or_reuse_integer_ids():
    statement = reset.truncate_statement()
    assert "CONTINUE IDENTITY RESTRICT" in statement
    assert "CASCADE" not in statement and "RESTART" not in statement
    assert 'SET LOCAL lock_timeout' in statement
    for name in reset.PROTECTED:
        assert 'public."' + name + '"' not in statement
    for name in reset.HISTORY:
        assert statement.count('public."' + name + '"') == 1


def test_unknown_target_does_not_inspect_any_container(monkeypatch):
    monkeypatch.setattr(reset, "inspect", lambda *_a, **_k: pytest.fail("Must guard before Docker"))
    with pytest.raises(RuntimeError, match="Unapproved"):
        reset.inventory("production")


def test_running_application_fails_before_backup(monkeypatch):
    project = reset.TARGETS["main"][0]
    monkeypatch.setattr(reset, "inspect", lambda name, **_kw: {
        "Name": "/" + name, "Config": {"Labels": {"com.docker.compose.project": project}},
        "State": {"Running": True, "Restarting": False},
    })
    with pytest.raises(RuntimeError, match="must be stopped"):
        reset.inventory("main", idle=True)


def test_wrong_compose_label_fails_closed(monkeypatch):
    monkeypatch.setattr(reset, "inspect", lambda *_a, **_kw: {
        "Config": {"Labels": {"com.docker.compose.project": "another-project"}}})
    with pytest.raises(RuntimeError, match="Compose project"):
        reset.inventory("main")


def test_unknown_public_table_fails_closed(monkeypatch):
    monkeypatch.setattr(reset, "table_names", lambda *_a, **_kw: reset.HISTORY | reset.PROTECTED | {"new_referencing_table"})
    with pytest.raises(RuntimeError, match="Unexpected public tables"):
        reset.fingerprint("unused")


def test_new_fk_from_protected_table_blocks_reset(monkeypatch):
    monkeypatch.setattr(reset, "sql", lambda *_a, **_kw: '[["cameras","events"]]')
    with pytest.raises(RuntimeError, match="non-history table"):
        reset.validate_references("unused")


def test_history_internal_fk_allowed(monkeypatch):
    monkeypatch.setattr(reset, "sql", lambda *_a, **_kw: '[["event_evidence","events"],["events","cameras"]]')
    reset.validate_references("unused")


def test_live_and_approved_streams_only_rotated(monkeypatch):
    identifier = "d7c668ac-da24-4d21-815e-026e28f4e6f9"
    keys = ["security-events-v1", "dashboard-event-updates-v1", "security-events-v1:behavior-transition",
            "worker-runtime-v1", "unrelated", "live-frame-v1:" + identifier,
            "live-frame-v1-v2:" + identifier, "history-reset:old:security-events-v1"]
    monkeypatch.setattr(reset, "run", lambda *_a, **_kw: ("\n".join(keys) + "\n").encode())
    assert reset.redis_keys("unused") == sorted([keys[0], keys[1], keys[2], keys[5], keys[6]])


def test_unchanged_and_committed_empty_history_can_resume():
    original = baseline()
    reset.validate_reset_state(original, original)
    empty = {table: ({"rows": 0, "md5": "empty"} if table in reset.HISTORY else row)
             for table, row in original.items()}
    reset.validate_reset_state(empty, original)


def test_changed_history_requires_fresh_snapshot():
    original = baseline()
    changed = {**original, "events": {"rows": 3, "md5": "new"}}
    with pytest.raises(RuntimeError, match="fresh backup"):
        reset.validate_reset_state(changed, original)


@pytest.mark.parametrize("table", sorted(reset.PROTECTED))
def test_each_protected_table_change_blocks_reset(table):
    original = baseline()
    changed = {**original, table: {"rows": 3, "md5": "changed"}}
    with pytest.raises(RuntimeError, match="Protected"):
        reset.validate_reset_state(changed, original)


def test_cli_missing_approval_cannot_mutate(monkeypatch):
    monkeypatch.setattr("sys.argv", [str(MODULE), "snapshot", "--target", "main"])
    monkeypatch.setattr(reset, "snapshot", lambda *_a: pytest.fail("Must require explicit flag"))
    with pytest.raises(RuntimeError, match="Explicit approved"):
        reset.main()


def test_wrong_target_snapshot_cannot_touch_database(monkeypatch, tmp_path):
    monkeypatch.setattr(reset, "run_directory", lambda _value: tmp_path)
    (tmp_path / "manifest.json").write_text('{"target":"trial","run":"' + "a" * 32 + '","restore_verified":true}', encoding="utf-8")
    monkeypatch.setattr(reset, "run", lambda *_a, **_kw: pytest.fail("Must reject target mismatch before Docker"))
    with pytest.raises(RuntimeError, match="different target"):
        reset.reset("main", "a" * 32)

def test_inventory_is_stable_when_docker_reorders_the_same_mounts(monkeypatch):
    project=reset.TARGETS["main"][0]
    mounts=[{"Type":"bind","Source":"/model","Destination":"/workspace/models"},
            {"Type":"volume","Source":"/media","Destination":"/workspace/media"}]
    def inspect(_name,**_options):
        return {"Id":"unchanged","Image":"pinned", "Config":{"Labels":{"com.docker.compose.project":project}},
                "State":{"Running":True,"Restarting":False},"Mounts":list(mounts),
                "HostConfig":{"PortBindings":{"8080/tcp":[{"HostPort":"18082","HostIp":"127.0.0.1"}]}}}
    monkeypatch.setattr(reset,"inspect",inspect)
    first=reset.inventory("main")
    mounts.reverse()
    assert reset.inventory("main")==first
    mounts[0]={**mounts[0],"Source":"/changed"}
    assert reset.inventory("main")!=first
