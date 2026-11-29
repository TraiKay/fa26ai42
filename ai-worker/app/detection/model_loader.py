"""One checkpoint loader for direct inference and the shared camera runtime."""
import hashlib
import json
import sys
from pathlib import Path

from app.detection.coord_attention import CoordAttn, register_coord_attention


def load_yolo_model(path):
    try:
        from ultralytics import YOLO
    except ImportError as error:
        raise RuntimeError("Ultralytics is required to load a YOLO model") from error

    register_coord_attention()
    weights = Path(path)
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
    print(json.dumps({"event": "model_loaded", "file": weights.name, "sha256": after,
                      "class_names": model.names, "coord_attention_layers": len(attention)}), file=sys.stderr, flush=True)
    return model
