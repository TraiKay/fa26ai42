import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("prepare_alerts_rollout", Path(__file__).resolve().parents[2] / "tools" / "prepare_alerts_rollout.py")
rollout = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rollout)


@pytest.mark.parametrize("name", ["fa26ai42", "public", "fa26ai42_migration_test", "fa26ai42_rollout_clone_abc;drop database x", "fa26ai42_rollout_clone_../../x"])
def test_rejects_non_clone_database_targets(name):
    with pytest.raises(ValueError):
        rollout.validate_clone_name(name)


@pytest.mark.parametrize("kind", ["clone", "restore"])
def test_accepts_only_generated_clone_names(kind):
    name = f"fa26ai42_rollout_{kind}_20261126080000_abcd1234"
    assert rollout.validate_clone_name(name) == name


def test_backup_uses_exclusive_binary_file_and_retains_existing_artifact(tmp_path, monkeypatch):
    archive = tmp_path / "source.dump"
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        kwargs["stdout"].write(b"PGDMP\x00\xff\r\n")

    monkeypatch.setattr(rollout.subprocess, "run", run)
    report = rollout.write_backup(archive)
    assert archive.read_bytes() == b"PGDMP\x00\xff\r\n"
    assert report["bytes"] == 9
    assert len(report["sha256"]) == 64
    assert calls[0][:4] == ["docker", "exec", "fa26ai42-wall-preview-postgres-1", "pg_dump"]
    assert "--format=custom" in calls[0]
    with pytest.raises(FileExistsError):
        rollout.write_backup(archive)


def test_failed_backup_never_yields_success_metadata(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("failed")
    monkeypatch.setattr(rollout.subprocess, "run", fail)
    with pytest.raises(RuntimeError):
        rollout.write_backup(tmp_path / "partial.dump")


def test_restore_is_guarded_and_never_uses_clean_or_source_container(monkeypatch):
    calls = []
    monkeypatch.setattr(rollout, "docker", lambda *args: calls.append(args))
    with pytest.raises(ValueError):
        rollout.create_and_restore("fa26ai42", "/tmp/test.dump")
    assert not calls
    name = "fa26ai42_rollout_clone_20261126080000_abcd1234"
    rollout.create_and_restore(name, "/tmp/test.dump")
    assert len(calls) == 2
    assert all(call[:2] == ("exec", rollout.TEST) for call in calls)
    assert "--clean" not in calls[1]
    assert calls[1][calls[1].index("--dbname") + 1] == name


def test_invalid_archive_stays_available_for_review(tmp_path, monkeypatch):
    monkeypatch.setattr(rollout.subprocess, "run", lambda *args, **kwargs: kwargs["stdout"].write(b"not-a-pg-dump"))
    archive = tmp_path / "invalid.dump"
    with pytest.raises(ValueError):
        rollout.write_backup(archive)
    assert archive.read_bytes() == b"not-a-pg-dump"


def test_default_cli_is_help_only(monkeypatch, capsys):
    monkeypatch.setattr(rollout.sys, "argv", ["prepare_alerts_rollout.py"])
    monkeypatch.setattr(rollout, "rehearse", lambda *args: pytest.fail("Must require an explicit rehearsal flag"))
    assert rollout.main() == 0
    assert "--rehearse" in capsys.readouterr().out
