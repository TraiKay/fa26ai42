import pytest

from app.runtime_config import camera_configuration, camera_zones, resolve_source


def test_scoped_merge_does_not_change_base_and_scales_roi_coordinates(tmp_path):
    ai = {"detector": {"confidence_threshold": 0.25}}
    events = {"timing": {"debounce_seconds": 1}}
    camera = {"public_id": "camera", "rois": [
        {"public_id": "roi", "name": "Vùng", "enabled": True, "rule_type": "intrusion",
         "polygon": [[0.1, 0.2], [0.8, 0.2], [0.4, 0.7]],
         "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
         "groups_watched": ["people"], "groups_forbidden": [], "rule_parameters": {}}
    ]}
    overrides = [
        {"scope": "global", "scope_public_id": None, "config": {"timing": {"debounce_seconds": 2}}},
        {"scope": "camera", "scope_public_id": "camera", "config": {"detector": {"confidence_threshold": 0.5}}},
        {"scope": "camera", "scope_public_id": "other", "config": {"timing": {"debounce_seconds": 99}}},
    ]
    merged_ai, merged_events = camera_configuration(ai, events, camera["public_id"], overrides)
    assert merged_ai["detector"]["confidence_threshold"] == 0.5
    assert merged_events["timing"]["debounce_seconds"] == 2
    assert ai["detector"]["confidence_threshold"] == 0.25 and events["timing"]["debounce_seconds"] == 1
    zones = camera_zones(camera["rois"], 100, 200)
    assert zones.get("roi").polygon == ((10, 40), (80, 40), (40, 140))
    camera["rois"][0]["coordinate_space"] = {"mode": "pixel", "width": 100, "height": 200}
    assert camera_zones(camera["rois"], 200, 400).get("roi").polygon[0] == (0.2, 0.4)


def test_source_is_relative_to_video_root_and_credentials_only_come_from_environment(tmp_path):
    camera = {"source_type": "file", "source_uri": "samples/test.mp4", "secret_ref": None}
    assert resolve_source(camera, tmp_path, {}) == str(tmp_path / "samples/test.mp4")
    camera.update(source_type="rtsp", source_uri="rtsp://camera.test/live", secret_ref="GATE_AUTH")
    assert resolve_source(camera, tmp_path, {"GATE_AUTH": "viewer:p@ss"}) == "rtsp://viewer:p%40ss@camera.test/live"
    camera["secret_ref"] = None
    assert resolve_source(camera, tmp_path, {}) == "rtsp://camera.test/live"


@pytest.mark.parametrize("source", ["../outside.mp4", "/outside.mp4", "C:/outside.mp4"])
def test_source_rejects_file_escape(tmp_path, source):
    with pytest.raises(ValueError):
        resolve_source({"source_type": "file", "source_uri": source, "secret_ref": None}, tmp_path, {})
