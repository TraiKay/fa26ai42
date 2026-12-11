import json
from pathlib import Path

import pytest

from app.config.behavior_config import camera_behavior_config, gathering_settings, load_behavior_tracking, roi_near_moto_settings


@pytest.mark.parametrize(("version", "tracking", "error"), [
    ("2.0.0", {}, "configuration version"),
    ("1.0.0", {"recovery_seconds": 1.5}, "requires recovery_seconds"),
    ("1.0.0", {"recovery_seconds": True, "recovery_distance_ratio": 0.04}, "finite and positive"),
    ("1.0.0", {"recovery_seconds": -1, "recovery_distance_ratio": 0.04}, "finite and positive"),
    ("1.0.0", {"recovery_seconds": 1.5, "recovery_distance_ratio": 4}, "ratio must be"),
])
def test_invalid_behavior_recovery_setting_is_rejected(tmp_path, version, tracking, error):
    path = tmp_path / "behaviors.yaml"
    path.write_text(json.dumps({"schema_version": version, "tracking": tracking}), encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        load_behavior_tracking(path)


def roi_config(config, roi_id="parking"):
    return {"scope": "roi", "scope_public_id": roi_id, "config": {"behaviors": {"near_moto": config}}}


def test_moto_defaults_resolve_only_for_an_explicitly_selected_roi():
    path = Path(__file__).resolve().parents[3] / "config" / "behaviors.yaml"
    global_override = {"scope": "global", "scope_public_id": None,
                       "config": {"behaviors": {"near_moto": {"confirm_seconds": 4}}}}
    parking = roi_config({"enabled": True, "schedules": [{"days": [1, 4], "start": "23:00", "end": "05:00"}]})
    overrides = [global_override, parking, roi_config({"enabled": False}, "entry")]
    current = camera_behavior_config(path, "camera", overrides)
    effective = roi_near_moto_settings(current, "parking", overrides)
    assert effective.enabled and effective.confirm_seconds == 4
    assert effective.schedules[0].days == (1, 4)
    assert not roi_near_moto_settings(current, "entry", overrides).enabled
    assert not roi_near_moto_settings(current, "other", overrides).enabled


@pytest.mark.parametrize(("parameters", "error"), [
    ({"schedules": []}, "at least one schedule"),
    ({"schedules": [{"days": [1, 1], "start": "23:00", "end": "05:00"}]}, "unique integers"),
    ({"schedules": [{"days": [True], "start": "23:00", "end": "05:00"}]}, "unique integers"),
    ({"schedules": [{"days": [1], "start": "9:30", "end": "05:00"}]}, "HH:MM"),
    ({"schedules": [{"days": [1], "start": "06:00", "end": "06:00"}]}, "must differ"),
    ({"distance_ratio": 1.1}, "distance_ratio"),
    ({"confirm_seconds": 0}, "confirm_seconds"),
])
def test_invalid_near_moto_roi_configuration_is_rejected(parameters, error):
    path = Path(__file__).resolve().parents[3] / "config" / "behaviors.yaml"
    current = camera_behavior_config(path, "camera", [])
    with pytest.raises(ValueError, match=error):
        roi_near_moto_settings(current, "parking", [roi_config({"enabled": True, **parameters})])


@pytest.mark.parametrize(("parameters", "error"), [
    ({"enabled": 1}, "Invalid gathering switch"),
    ({"threshold_seconds": 0}, "threshold_seconds"),
    ({"max_group_span_ratio": 2}, "max_group_span_ratio"),
    ({"max_motion_ratio": False}, "max_motion_ratio"),
    ({"motion_window_seconds": -3}, "motion_window_seconds"),
])
def test_invalid_gathering_setting_is_rejected(parameters, error):
    path = Path(__file__).resolve().parents[3] / "config" / "behaviors.yaml"
    overrides = [{"scope": "camera", "scope_public_id": "camera", "config": {"behaviors": {"gathering": parameters}}}]
    with pytest.raises(ValueError, match=error):
        gathering_settings(camera_behavior_config(path, "camera", overrides))


def test_gathering_defaults_off_but_respects_global_and_camera_values():
    path = Path(__file__).resolve().parents[3] / "config" / "behaviors.yaml"
    default = gathering_settings(camera_behavior_config(path, "camera-a", []))
    assert not default.enabled and default.threshold_seconds == 30
    overrides = [
        {"scope": "global", "scope_public_id": None,
         "config": {"behaviors": {"gathering": {"enabled": True, "threshold_seconds": 25}}}},
        {"scope": "camera", "scope_public_id": "camera-a",
         "config": {"behaviors": {"gathering": {"enabled": False, "threshold_seconds": 15}}}},
    ]
    first = gathering_settings(camera_behavior_config(path, "camera-a", overrides))
    second = gathering_settings(camera_behavior_config(path, "camera-b", overrides))
    assert not first.enabled and first.threshold_seconds == 15
    assert second.enabled and second.threshold_seconds == 25
    assert gathering_settings({"schema_version": "1.2.0"}) is None


def test_near_moto_v15_defaults_and_always_on_mode():
    path = Path(__file__).resolve().parents[3] / "config" / "behaviors.yaml"
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["schema_version"] == "1.5.0"
    assert raw["near_moto"]["confirm_seconds"] == 5
    assert raw["near_moto"]["always_on"] is False

    overrides = [roi_config({"enabled": True, "always_on": True, "schedules": []})]
    current = camera_behavior_config(path, "camera", overrides)
    effective = roi_near_moto_settings(current, "parking", overrides)
    assert effective.enabled is True
    assert effective.always_on is True
    assert effective.schedules == ()
    assert effective.confirm_seconds == 5

    bad_overrides = [roi_config({"enabled": True, "always_on": "yes", "schedules": []})]
    with pytest.raises(ValueError, match="always_on|switch"):
        roi_near_moto_settings(current, "parking", bad_overrides)
