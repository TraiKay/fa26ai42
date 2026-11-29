"""Deployment guard tests without contacting Docker or the live database."""
from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import deploy_individual_alerts as release


def definition():
    services = {name: {"image": "old", "environment": {"DATABASE_PASSWORD": "fake-test"},
                       "volumes": [{"target": "/workspace/media", "source": "kept_media"}]}
                for name in release.BACKEND_SERVICES}
    services.update(postgres={"image": "fixed-pg"}, redis={"image": "fixed-redis"},
                    frontend={"ports": [{"published": "18082"}]},
                    **{"ai-worker": {"environment": {"ENABLE_BEHAVIOR_TRACKING": "1", "ENABLE_BEHAVIOR_OUTPUT": "1"},
                                     "volumes": [{"target": "/workspace/media", "source": "kept_media"},
                                                 {"target": "/workspace/models", "source": "supplied_models"},
                                                 {"target": "/workspace/config", "source": "old_config"},
                                                 {"target": "/workspace/ai-worker/app", "source": "old_app"}]}})
    return services


def candidate():
    services = definition()
    for name in release.BACKEND_SERVICES:
        services[name]["image"] = "new-image"
        services[name]["environment"]["DASHBOARD_PUBLIC_BASE_URL"] = "http://127.0.0.1:18082"
    return services


def test_allowed_delta_keeps_storage_credentials_and_source_mounts():
    release.verify_config_delta(definition(), candidate(), "main", "new-image")


@pytest.mark.parametrize("service", ["postgres", "redis"])
def test_storage_change_is_refused(service):
    changed = candidate()
    changed[service]["image"] = "different"
    with pytest.raises(RuntimeError, match="Storage service"):
        release.verify_config_delta(definition(), changed, "main", "new-image")


def test_frontend_port_change_is_refused():
    changed = candidate()
    changed["frontend"]["ports"] = [{"published": "8080"}]
    with pytest.raises(RuntimeError, match="binding"):
        release.verify_config_delta(definition(), changed, "main", "new-image")


@pytest.mark.parametrize("service", release.BACKEND_SERVICES)
def test_backend_environment_change_is_refused(service):
    changed = candidate()
    changed[service]["environment"]["DATABASE_PASSWORD"] = "other"
    with pytest.raises(RuntimeError, match="environment change"):
        release.verify_config_delta(definition(), changed, "main", "new-image")


@pytest.mark.parametrize("destination", ["/workspace/media", "/workspace/models"])
def test_video_or_model_mount_change_is_refused(destination):
    changed = candidate()
    next(row for row in changed["ai-worker"]["volumes"] if row["target"] == destination)["source"] = "other-volume"
    with pytest.raises(RuntimeError, match="video/model/media mount"):
        release.verify_config_delta(definition(), changed, "main", "new-image")


def test_dropping_source_mount_is_refused():
    changed = candidate()
    changed["ai-worker"]["volumes"].pop()
    with pytest.raises(RuntimeError, match="mount targets"):
        release.verify_config_delta(definition(), changed, "main", "new-image")


def test_other_ai_environment_changes_are_refused():
    changed = candidate()
    changed["ai-worker"]["environment"]["ENABLE_BEHAVIOR_TRACKING"] = "0"
    with pytest.raises(RuntimeError, match="AI environment"):
        release.verify_config_delta(definition(), changed, "main", "new-image")


def test_nested_tracking_bind_points_to_latest_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    folder = tmp_path / "release"
    tracking = folder / "worker-app/tracking/track_state_manager.py"
    tracking.parent.mkdir(parents=True)
    tracking.write_text("# New code", encoding="utf-8")
    value = release.overlay_definition(folder, "trial", "new", {"volumes": [
        {"target": "/workspace/ai-worker/app/tracking/track_state_manager.py", "source": "old"}]})
    mounts = value["services"]["ai-worker"]["volumes"]
    assert "./release/worker-app/tracking/track_state_manager.py:/workspace/ai-worker/app/tracking/track_state_manager.py:ro" in mounts
    assert value["services"]["backend"]["environment"]["DASHBOARD_PUBLIC_BASE_URL"] == "http://127.0.0.1:60381"


def test_unknown_nested_override_requires_review(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="Nested AI override"):
        release.overlay_definition(tmp_path / "release", "trial", "new", {"volumes": [
            {"target": "/workspace/ai-worker/app/missing.py", "source": "old"}]})


@pytest.mark.parametrize("value", ["..", "", "a" * 31, "Z" * 32, "../" + "a" * 32])
def test_release_id_cannot_escape_package_root(value):
    with pytest.raises(RuntimeError, match="Invalid release"):
        release.release_directory(value)


def test_package_must_remain_inside_workspace(tmp_path):
    with pytest.raises(RuntimeError, match="inside reuse_project"):
        release.workspace_path(tmp_path)


def test_activation_flag_required_before_any_docker(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["deploy_individual_alerts.py", "activate", "--target", "main", "--run", "a" * 32])
    monkeypatch.setattr(release, "activate", lambda *_a: pytest.fail("Unapproved activation must not run"))
    with pytest.raises(RuntimeError, match="Approved deployment"):
        release.main()


def test_rehearsal_proof_required_before_target_inventory(monkeypatch, tmp_path):
    monkeypatch.setattr(release, "load_package", lambda _value: (tmp_path, {"backend_id": "image"}))
    monkeypatch.setattr(release, "read", lambda _path: {"status": "failed", "run": "a" * 32,
                                                       "backend_id": "image", "source_deployments_unchanged": True})
    monkeypatch.setattr(release.history, "inventory", lambda *_a, **_kw: pytest.fail("Must guard proof first"))
    with pytest.raises(RuntimeError, match="both clone rehearsals"):
        release.activate("main", "a" * 32, "b" * 32)


def test_config_conversion_code_uses_reviewed_checksum():
    code = release.conversion_code(True, "abc-reviewed")
    compile(code, "conversion", "exec")
    assert "apply_conversion(session,actor.id,'abc-reviewed')" in code
    assert "plan['blockers']" in code
    assert "password" not in code and "DATABASE_URL" not in code
