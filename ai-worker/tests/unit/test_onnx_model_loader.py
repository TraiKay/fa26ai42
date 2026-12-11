"""Unit tests for ONNX model loading, export verification helpers, and .onnx -> .pt fallback."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from app.config.ai_config import ModelCandidateConfig
from app.detection.model_chain import ModelChain
from app.detection.model_loader import EXPECTED_CLASS_NAMES, load_yolo_model

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import export_onnx  # noqa: E402


def _install_fake_ultralytics(monkeypatch: pytest.MonkeyPatch, factory):
    fake_ultralytics = ModuleType("ultralytics")
    fake_ultralytics.YOLO = factory
    monkeypatch.setitem(sys.modules, "ultralytics", fake_ultralytics)


def test_load_yolo_model_supports_onnx_without_torch_modules(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    onnx_file = tmp_path / "yolov10n.onnx"
    onnx_file.write_bytes(b"fake-onnx-model-bytes")
    calls: list[tuple[str, str | None]] = []

    def fake_yolo(path: str, task: str | None = None):
        calls.append((path, task))
        # Ultralytics ONNXBackend keeps `.model` as a path string instead of an nn.Module.
        return SimpleNamespace(model=path, names=dict(EXPECTED_CLASS_NAMES))

    _install_fake_ultralytics(monkeypatch, fake_yolo)

    loaded = load_yolo_model(onnx_file)

    assert loaded.names == EXPECTED_CLASS_NAMES
    assert calls == [(str(onnx_file), "detect")]
    receipt = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert receipt["event"] == "model_loaded"
    assert receipt["format"] == "onnx"
    assert receipt["file"] == "yolov10n.onnx"
    assert "coord_attention_layers" not in receipt


def test_load_yolo_model_accepts_onnx_list_names(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    onnx_file = tmp_path / "yolov10n.onnx"
    onnx_file.write_bytes(b"fake-onnx-model-bytes")

    def fake_yolo(path: str, task: str | None = None):
        return SimpleNamespace(
            model=path,
            names=[EXPECTED_CLASS_NAMES[idx] for idx in sorted(EXPECTED_CLASS_NAMES)],
        )

    _install_fake_ultralytics(monkeypatch, fake_yolo)

    loaded = load_yolo_model(onnx_file)
    assert loaded.names == ["moto", "truck", "bus", "person", "car"]


def test_load_yolo_model_rejects_onnx_with_unexpected_class_names(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    onnx_file = tmp_path / "bad.onnx"
    onnx_file.write_bytes(b"fake-onnx-model-bytes")

    def fake_yolo(path: str, task: str | None = None):
        return SimpleNamespace(model=path, names={0: "person"})

    _install_fake_ultralytics(monkeypatch, fake_yolo)

    with pytest.raises(RuntimeError, match="ONNX model class names mismatch"):
        load_yolo_model(onnx_file)


def test_load_yolo_model_rejects_onnx_mutated_during_load(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    onnx_file = tmp_path / "mutated.onnx"
    onnx_file.write_bytes(b"before")

    def fake_yolo(path: str, task: str | None = None):
        Path(path).write_bytes(b"after")
        return SimpleNamespace(model=path, names=dict(EXPECTED_CLASS_NAMES))

    _install_fake_ultralytics(monkeypatch, fake_yolo)

    with pytest.raises(RuntimeError, match="Model weights changed during loading"):
        load_yolo_model(onnx_file)


def test_model_chain_prefers_onnx_and_falls_back_to_pt(tmp_path: Path) -> None:
    onnx_file = tmp_path / "yolov10n.onnx"
    pt_file = tmp_path / "yolov10n.pt"
    onnx_file.write_bytes(b"onnx-bytes")
    pt_file.write_bytes(b"pt-bytes")

    candidates = (
        ModelCandidateConfig(name="yolov10n", path=str(onnx_file), enabled=True, verified=True),
        ModelCandidateConfig(name="yolov10n", path=str(pt_file), enabled=True, verified=True),
    )
    chain = ModelChain(candidates, project_root=tmp_path)

    loaded_paths: list[Path] = []

    def happy_loader(name: str, candidate: Path):
        loaded_paths.append(candidate)
        return {"name": name, "loaded": candidate.name}

    result = chain.load_first_ready(happy_loader)
    assert result.candidate.path == str(onnx_file)
    assert result.resolved_path == onnx_file
    assert result.value == {"name": "yolov10n", "loaded": "yolov10n.onnx"}
    assert loaded_paths == [onnx_file]

    fallback_calls: list[Path] = []

    def fallback_loader(name: str, candidate: Path):
        fallback_calls.append(candidate)
        if candidate.suffix == ".onnx":
            raise RuntimeError("ONNX Runtime failed to initialize")
        return {"name": name, "loaded": candidate.name}

    fallback_result = chain.load_first_ready(fallback_loader)
    assert fallback_result.candidate.path == str(pt_file)
    assert fallback_result.resolved_path == pt_file
    assert fallback_result.value == {"name": "yolov10n", "loaded": "yolov10n.pt"}
    assert fallback_calls == [onnx_file, pt_file]


def test_export_onnx_verify_source_rejects_bad_manifest_digest(tmp_path: Path) -> None:
    weights = tmp_path / "yolov10n.pt"
    weights.write_bytes(b"real-pt-bytes")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"models": [{"name": "yolov10n.pt", "sha256": "0" * 64}]}),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        export_onnx._verify_source_weights(
            weights,
            manifest_path=manifest,
            expected_sha256=None,
        )
