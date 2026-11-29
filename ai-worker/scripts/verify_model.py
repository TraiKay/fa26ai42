"""Verify the configured model artifact and run one real inference."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

AI_WORKER_ROOT = Path(__file__).resolve().parents[1]
REUSE_PROJECT_ROOT = AI_WORKER_ROOT.parent
sys.path.insert(0, str(AI_WORKER_ROOT))

RUNTIME_ROOT = AI_WORKER_ROOT / ".runtime"
os.environ.setdefault("YOLO_CONFIG_DIR", str(RUNTIME_ROOT / "ultralytics"))

import numpy as np
import torch
import ultralytics

from app.config.ai_config import load_ai_config, resolve_device
from app.detection.detector import UltralyticsDetector
from app.detection.model_chain import ModelChain


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as model_file:
        for chunk in iter(lambda: model_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _load_manifest() -> dict[str, Any]:
    manifest_path = REUSE_PROJECT_ROOT / "models" / "manifest.json"
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def main() -> int:
    config = load_ai_config(REUSE_PROJECT_ROOT / "config" / "ai.yaml")
    manifest = _load_manifest()
    artifacts = {artifact["name"]: artifact for artifact in manifest["artifacts"]}
    chain = ModelChain(config.model_chain, REUSE_PROJECT_ROOT)
    statuses = chain.statuses()
    device = resolve_device(config.detector.device, torch.cuda.is_available())

    def load_candidate(name: str, model_path: Path) -> UltralyticsDetector:
        artifact = artifacts.get(name)
        if artifact is None:
            raise RuntimeError(f"artifact manifest has no entry for {name}")
        if model_path.stat().st_size != artifact["size_bytes"]:
            raise RuntimeError(f"artifact size mismatch for {name}")
        if _sha256(model_path) != artifact["sha256"]:
            raise RuntimeError(f"artifact SHA-256 mismatch for {name}")

        detector = UltralyticsDetector(
            model_path=str(model_path),
            class_names=config.class_names,
            confidence_threshold=config.detector.confidence_threshold,
            iou_threshold=config.detector.iou_threshold,
            device=device,
        )
        model_names = {int(class_id): name for class_id, name in detector.model.names.items()}
        expected_names = {int(class_id): name for class_id, name in artifact["class_names"].items()}
        if model_names != expected_names or model_names != config.class_names:
            raise RuntimeError(
                f"class mapping mismatch: model={model_names}, "
                f"manifest={expected_names}, config={config.class_names}"
            )
        return detector

    loaded = chain.load_first_ready(load_candidate)
    detections = loaded.value.detect(np.zeros((640, 640, 3), dtype=np.uint8))
    tensor_value = float((torch.ones(1, device=device) * 2).cpu().item())
    report = {
        "model": loaded.candidate.name,
        "model_path": str(loaded.resolved_path),
        "model_size_bytes": loaded.resolved_path.stat().st_size,
        "model_sha256": _sha256(loaded.resolved_path),
        "class_names": config.class_names,
        "model_chain": {
            status.candidate.name: status.readiness.value for status in statuses
        },
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "ultralytics": ultralytics.__version__,
        "cuda_available": torch.cuda.is_available(),
        "cuda_runtime": torch.version.cuda,
        "device": device,
        "device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "cuda_tensor_value": tensor_value,
        "black_frame_detection_count": len(detections),
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
