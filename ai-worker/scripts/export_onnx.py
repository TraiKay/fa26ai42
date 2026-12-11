"""Export owner-supplied YOLOv10n .pt weights to static FP32 ONNX without retraining."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

AI_WORKER_ROOT = Path(__file__).resolve().parents[1]
if str(AI_WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_WORKER_ROOT))

EXPECTED_CLASS_NAMES: dict[int, str] = {
    0: "moto",
    1: "truck",
    2: "bus",
    3: "person",
    4: "car",
}


def sha256_file(path: Path) -> str:
    """Return lowercase hexadecimal SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest().lower()


def _extract_sha256_entries(node: Any, target_name: str, found: list[str]) -> None:
    if isinstance(node, dict):
        name_val = node.get("filename") or node.get("file") or node.get("name")
        path_val = node.get("path")
        sha_val = node.get("sha256")
        if isinstance(sha_val, str) and sha_val.strip():
            matches_name = (
                (isinstance(name_val, str) and Path(name_val).name == target_name)
                or (isinstance(path_val, str) and Path(path_val).name == target_name)
            )
            if matches_name:
                found.append(sha_val.strip().lower())
        if target_name in node and isinstance(node[target_name], dict):
            nested_sha = node[target_name].get("sha256")
            if isinstance(nested_sha, str) and nested_sha.strip():
                found.append(nested_sha.strip().lower())
        for value in node.values():
            _extract_sha256_entries(value, target_name, found)
    elif isinstance(node, list):
        for item in node:
            _extract_sha256_entries(item, target_name, found)


def _find_manifest_sha256(manifest_path: Path, filename: str) -> str | None:
    """Look up an expected SHA-256 checksum for filename inside a JSON manifest."""
    if not manifest_path.is_file():
        return None
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    found: list[str] = []
    _extract_sha256_entries(payload, filename, found)
    return found[0] if found else None


def _verify_source_weights(
    source: Path,
    *,
    manifest_path: Path | None,
    expected_sha256: str | None,
) -> str:
    if not source.is_file():
        raise FileNotFoundError(f"Source checkpoint not found: {source}")
    if source.suffix.lower() != ".pt":
        raise ValueError(f"Expected a .pt checkpoint for export, got: {source.name}")
    actual_sha = sha256_file(source)
    reference_sha = expected_sha256.strip().lower() if expected_sha256 else None
    if reference_sha is None and manifest_path is not None:
        reference_sha = _find_manifest_sha256(manifest_path, source.name)
    if reference_sha is not None and actual_sha != reference_sha:
        raise RuntimeError(
            f"Source checkpoint SHA-256 mismatch for {source.name}: expected {reference_sha}, got {actual_sha}"
        )
    return actual_sha


def _normalize_names(raw_names: Any) -> dict[int, str]:
    if isinstance(raw_names, dict):
        return {int(k): str(v) for k, v in raw_names.items()}
    if isinstance(raw_names, list):
        return {idx: str(name) for idx, name in enumerate(raw_names)}
    raise RuntimeError(f"Unexpected class names container: {type(raw_names).__name__}")


def _validate_onnx_artifact(onnx_path: Path, expected_names: dict[int, str], imgsz: int) -> dict[str, Any]:
    """Validate serialized ONNX graph structure, static shape, metadata names, and dummy pass."""
    try:
        import numpy as np
        import onnx
        import onnxruntime as ort
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError(f"Missing ONNX verification dependency: {exc}") from exc

    onnx.checker.check_model(str(onnx_path))

    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    inputs = session.get_inputs()
    outputs = session.get_outputs()
    if len(inputs) != 1:
        raise RuntimeError(f"Expected 1 ONNX input tensor, got {len(inputs)}")
    input_shape = inputs[0].shape
    expected_shape = [1, 3, imgsz, imgsz]
    if list(input_shape) != expected_shape:
        raise RuntimeError(f"Expected static ONNX input shape {expected_shape}, got {input_shape}")

    dummy_input = np.zeros((1, 3, imgsz, imgsz), dtype=np.float32)
    dummy_outputs = session.run(None, {inputs[0].name: dummy_input})
    if not dummy_outputs:
        raise RuntimeError("ONNX dummy inference returned no outputs")

    yolo_onnx = YOLO(str(onnx_path), task="detect")
    actual_names = _normalize_names(yolo_onnx.names)
    if actual_names != expected_names:
        raise RuntimeError(f"ONNX metadata names mismatch: expected {expected_names}, got {actual_names}")

    return {
        "input_name": inputs[0].name,
        "input_shape": list(input_shape),
        "output_shapes": [list(out.shape) for out in outputs],
        "class_names": actual_names,
        "ort_available_providers": ort.get_available_providers(),
    }


def export_onnx(
    source: Path,
    output: Path,
    *,
    imgsz: int = 640,
    simplify: bool = True,
    opset: int | None = None,
    manifest_path: Path | None = None,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    """Export source .pt checkpoint to a validated static FP32 .onnx file atomically."""
    from ultralytics import YOLO

    from app.detection.coord_attention import register_coord_attention

    before_sha = _verify_source_weights(
        source,
        manifest_path=manifest_path,
        expected_sha256=expected_sha256,
    )
    register_coord_attention()

    with tempfile.TemporaryDirectory(prefix="fa26ai42-onnx-export-") as tmp_dir:
        staging_dir = Path(tmp_dir)
        staged_pt = staging_dir / source.name
        shutil.copy2(source, staged_pt)

        pt_model = YOLO(str(staged_pt))
        pt_names = _normalize_names(pt_model.names)
        if pt_names != EXPECTED_CLASS_NAMES:
            raise RuntimeError(
                f"Source .pt class names mismatch: expected {EXPECTED_CLASS_NAMES}, got {pt_names}"
            )

        export_kwargs: dict[str, Any] = {
            "format": "onnx",
            "imgsz": imgsz,
            "dynamic": False,
            "simplify": simplify,
        }
        if opset is not None:
            export_kwargs["opset"] = opset

        exported = Path(pt_model.export(**export_kwargs))
        if not exported.is_file():
            raise RuntimeError(f"Ultralytics export did not produce an ONNX file at {exported}")

        validation = _validate_onnx_artifact(exported, EXPECTED_CLASS_NAMES, imgsz)

        output.parent.mkdir(parents=True, exist_ok=True)
        temp_target = output.with_name(f".{output.name}.tmp")
        try:
            shutil.copy2(exported, temp_target)
            os.replace(temp_target, output)
        finally:
            if temp_target.exists():
                temp_target.unlink()

    after_sha = sha256_file(source)
    if after_sha != before_sha:
        raise RuntimeError("Source .pt checkpoint changed unexpectedly during export")

    return {
        "status": "exported",
        "source": str(source),
        "source_sha256": after_sha,
        "output": str(output),
        "output_sha256": sha256_file(output),
        "output_size_bytes": output.stat().st_size,
        "imgsz": imgsz,
        "dynamic": False,
        "fp16": False,
        "simplify": simplify,
        "opset": opset,
        **validation,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("models/yolov10n.pt"))
    parser.add_argument("--output", type=Path, default=Path("models/yolov10n.onnx"))
    parser.add_argument("--manifest", type=Path, default=Path("models/manifest.json"))
    parser.add_argument("--skip-manifest", action="store_true")
    parser.add_argument("--expected-sha256", default=None)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--no-simplify", action="store_true")
    parser.add_argument("--opset", type=int, default=None)
    args = parser.parse_args(argv)

    summary = export_onnx(
        args.source,
        args.output,
        imgsz=args.imgsz,
        simplify=not args.no_simplify,
        opset=args.opset,
        manifest_path=None if args.skip_manifest else args.manifest,
        expected_sha256=args.expected_sha256,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

