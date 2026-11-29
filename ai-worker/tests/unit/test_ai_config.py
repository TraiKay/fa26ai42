"""Tests for config loading and model-chain readiness."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.config.ai_config import AIConfig, load_ai_config, resolve_device
from app.detection.model_chain import ModelChain, ModelReadiness


def write_config(path: Path, model_path: str = "models/primary.pt") -> None:
    path.write_text(
        json.dumps(
            {
                "schema_version": "1.1.0",
                "model_chain": [
                    {"name": "yolov10n", "path": model_path, "enabled": True, "verified": True},
                    {"name": "yolov11n", "path": None, "enabled": False, "verified": False},
                    {"name": "yolov8n", "path": None, "enabled": False, "verified": False},
                ],
                "classes": [
                    {"id": 0, "name": "moto", "group": "two_wheelers"},
                    {"id": 1, "name": "truck", "group": "four_wheelers"},
                    {"id": 2, "name": "bus", "group": "four_wheelers"},
                    {"id": 3, "name": "person", "group": "people"},
                    {"id": 4, "name": "car", "group": "four_wheelers"},
                ],
                "detector": {"confidence_threshold": 0.25, "iou_threshold": 0.45, "device": "auto"},
                "tracker": {
                    "type": "bytetrack",
                    "track_high_threshold": 0.5,
                    "track_low_threshold": 0.1,
                    "new_track_threshold": 0.6,
                    "track_buffer_frames": 30,
                    "match_threshold": 0.8,
                    "class_vote_window": 15,
                    "id_recovery_window_frames": 30,
                    "id_recovery_iou_threshold": 0.30,
                    "id_recovery_distance_pixels": 80
                },
                "association": {
                    "person_moto": {
                        "enabled": True,
                        "max_distance_pixels": 80,
                        "minimum_overlap_ratio": 0.30,
                        "confirmation_frames": 5,
                        "release_frames": 10
                    }
                },
                "video": {
                    "latest_frame_only": True,
                    "reconnect_enabled": True,
                    "reconnect_initial_delay_seconds": 1,
                    "reconnect_max_delay_seconds": 30,
                    "reconnect_backoff_multiplier": 2
                }
            }
        ),
        encoding="utf-8",
    )


def test_load_ai_config_preserves_approved_class_mapping(tmp_path: Path) -> None:
    config_path = tmp_path / "ai.yaml"
    write_config(config_path)
    config = load_ai_config(config_path)
    assert isinstance(config, AIConfig)
    assert config.class_names == {0: "moto", 1: "truck", 2: "bus", 3: "person", 4: "car"}
    assert config.class_groups[3] == "people"
    assert config.tracker.id_recovery_iou_threshold == 0.30
    assert config.tracker.id_recovery_distance_pixels == 80
    assert config.association.person_moto.minimum_overlap_ratio == 0.30
    assert config.association.person_moto.confirmation_frames == 5


def test_load_ai_config_rejects_duplicate_class_ids(tmp_path: Path) -> None:
    config_path = tmp_path / "ai.yaml"
    write_config(config_path)
    data = json.loads(config_path.read_text(encoding="utf-8"))
    data["classes"][1]["id"] = 0
    config_path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="class IDs"):
        load_ai_config(config_path)


def test_load_ai_config_rejects_invalid_person_moto_threshold(tmp_path: Path) -> None:
    config_path = tmp_path / "ai.yaml"
    write_config(config_path)
    data = json.loads(config_path.read_text(encoding="utf-8"))
    data["association"]["person_moto"]["minimum_overlap_ratio"] = 1.1
    config_path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError, match="minimum_overlap_ratio"):
        load_ai_config(config_path)


@pytest.mark.parametrize(
    ("configured", "cuda_available", "expected"),
    [("auto", True, "cuda:0"), ("auto", False, "cpu"), ("cpu", True, "cpu"), ("cuda:1", True, "cuda:1")],
)
def test_resolve_device(configured: str, cuda_available: bool, expected: str) -> None:
    assert resolve_device(configured, cuda_available) == expected


def test_model_chain_reports_ready_disabled_and_missing(tmp_path: Path) -> None:
    config_path = tmp_path / "ai.yaml"
    write_config(config_path)
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "primary.pt").write_bytes(b"model")
    config = load_ai_config(config_path)
    chain = ModelChain(config.model_chain, project_root=tmp_path)
    statuses = chain.statuses()
    assert statuses[0].readiness is ModelReadiness.READY
    assert statuses[1].readiness is ModelReadiness.DISABLED
    assert statuses[2].readiness is ModelReadiness.DISABLED

    missing_config_path = tmp_path / "missing.yaml"
    write_config(missing_config_path, "models/missing.pt")
    missing = ModelChain(load_ai_config(missing_config_path).model_chain, project_root=tmp_path)
    assert missing.statuses()[0].readiness is ModelReadiness.MISSING


def test_model_chain_falls_through_failed_loader(tmp_path: Path) -> None:
    config_path = tmp_path / "ai.yaml"
    write_config(config_path)
    data = json.loads(config_path.read_text(encoding="utf-8"))
    data["model_chain"][1] = {
        "name": "yolov11n",
        "path": "models/fallback.pt",
        "enabled": True,
        "verified": True,
    }
    config_path.write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "primary.pt").write_bytes(b"primary")
    (tmp_path / "models" / "fallback.pt").write_bytes(b"fallback")
    chain = ModelChain(load_ai_config(config_path).model_chain, project_root=tmp_path)

    attempted: list[str] = []

    def loader(name: str, path: Path) -> str:
        attempted.append(name)
        if name == "yolov10n":
            raise RuntimeError("broken primary")
        return str(path)

    loaded = chain.load_first_ready(loader)
    assert attempted == ["yolov10n", "yolov11n"]
    assert loaded.candidate.name == "yolov11n"
    assert loaded.value.endswith("fallback.pt")
