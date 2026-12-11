"""One checkpoint loader for direct inference and the shared camera runtime."""
import hashlib
import json
import sys
from pathlib import Path

from app.detection.coord_attention import CoordAttn, register_coord_attention

EXPECTED_CLASS_NAMES = {
    0: "moto",
    1: "truck",
    2: "bus",
    3: "person",
    4: "car",
}


def _normalize_class_names(raw_names):
    if isinstance(raw_names, dict):
        return {int(k): str(v) for k, v in raw_names.items()}
    if isinstance(raw_names, (list, tuple)):
        return {idx: str(name) for idx, name in enumerate(raw_names)}
    return {}


def _load_onnx_model(weights: Path, YOLO):
    before = hashlib.sha256(weights.read_bytes()).hexdigest()
    model = YOLO(str(weights), task="detect")
    after = hashlib.sha256(weights.read_bytes()).hexdigest()
    if before != after:
        raise RuntimeError("Model weights changed during loading")
    names = _normalize_class_names(getattr(model, "names", None))
    if names != EXPECTED_CLASS_NAMES:
        raise RuntimeError(
            f"ONNX model class names mismatch: expected {EXPECTED_CLASS_NAMES}, got {names}"
        )
    receipt = {
        "event": "model_loaded",
        "format": "onnx",
        "file": weights.name,
        "sha256": after,
        "class_names": model.names,
    }
    try:
        import onnxruntime as ort

        receipt["ort_available_providers"] = ort.get_available_providers()
    except ImportError:
        pass
    print(json.dumps(receipt), file=sys.stderr, flush=True)
    return model


def _load_pytorch_model(weights: Path, YOLO):
    register_coord_attention()
    before = hashlib.sha256(weights.read_bytes()).hexdigest()
    model = YOLO(str(weights))
    after = hashlib.sha256(weights.read_bytes()).hexdigest()
    if before != after:
        raise RuntimeError("Model weights changed during loading")
    attention = [layer for layer in model.model.modules() if isinstance(layer, CoordAttn)]
    required = ("pool_h", "pool_w", "conv1", "bn1", "act", "conv_h", "conv_w")
    if any(getattr(layer, "initialized", False) is not True or
           not all(hasattr(layer, name) for name in required) for layer in attention):
        raise RuntimeError("CoordAttn checkpoint is incomplete; refusing random layer initialization")
    # Emitted by the process that actually loaded the bytes, not a later disk-only probe.
    print(json.dumps({"event": "model_loaded", "format": "pt", "file": weights.name, "sha256": after,
                      "class_names": model.names, "coord_attention_layers": len(attention)}), file=sys.stderr, flush=True)
    return model


def load_yolo_model(path):
    try:
        from ultralytics import YOLO
    except ImportError as error:
        raise RuntimeError("Ultralytics is required to load a YOLO model") from error

    weights = Path(path)
    if weights.suffix.lower() == ".onnx":
        return _load_onnx_model(weights, YOLO)
    return _load_pytorch_model(weights, YOLO)
