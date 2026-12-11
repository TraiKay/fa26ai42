import json
from pathlib import Path

import pytest

from app.config.postprocess_config import load_postprocess_config


def test_loads_repository_postprocess_config() -> None:
    root = Path(__file__).resolve().parents[3]
    cfg = load_postprocess_config(root, valid_class_names={"person", "moto", "car", "truck", "bus"})
    assert cfg.schema_version == "1.0.0"
    assert cfg.cross_class_suppression.enabled is True
    assert frozenset({"person", "moto"}) in cfg.cross_class_suppression.class_pairs
    assert 0 < cfg.cross_class_suppression.same_box_iou_threshold <= 1
    assert cfg.cross_class_suppression.mature_track_lock_frames >= cfg.cross_class_suppression.min_established_track_frames
    assert cfg.cross_class_suppression.class_aware_tracking is True
    assert cfg.cross_class_suppression.containment_exempt_confidence("person", "moto") == 0.70
    assert cfg.cross_class_suppression.containment_exempt_confidence("moto", "person") is None


def test_load_postprocess_config_rejects_missing_and_invalid_files(tmp_path: Path) -> None:
    missing = tmp_path / "postprocess.yaml"
    with pytest.raises(FileNotFoundError):
        load_postprocess_config(missing)

    malformed = tmp_path / "bad.yaml"
    malformed.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="not JSON-compatible"):
        load_postprocess_config(malformed)


@pytest.mark.parametrize(
    ("mutator", "pattern"),
    [
        (lambda d: d.__setitem__("schema_version", "2.0.0"), "schema_version"),
        (lambda d: d.__setitem__("extra", 1), "unexpected top-level"),
        (lambda d: d["cross_class_suppression"].pop("enabled"), "required keys"),
        (lambda d: d["cross_class_suppression"].__setitem__("enabled", "yes"), "boolean"),
        (lambda d: d["cross_class_suppression"].__setitem__("relabel_single_class_flips", 1), "boolean"),
        (lambda d: d["cross_class_suppression"].__setitem__("class_aware_tracking", "yes"), "boolean"),
        (lambda d: d["cross_class_suppression"].__setitem__("containment_exempt_min_confidence", []), "mapping"),
        (lambda d: d["cross_class_suppression"].__setitem__("containment_exempt_min_confidence", {"person": 0.7}), "candidate>:<existing"),
        (lambda d: d["cross_class_suppression"].__setitem__("containment_exempt_min_confidence", {"person:person": 0.7}), "two distinct"),
        (lambda d: d["cross_class_suppression"].__setitem__("containment_exempt_min_confidence", {"person:bicycle": 0.7}), "unknown class"),
        (lambda d: d["cross_class_suppression"].__setitem__("containment_exempt_min_confidence", {"person:moto": 1.2}), "0..1"),
        (lambda d: d["cross_class_suppression"].__setitem__("same_box_iou_threshold", 1.2), "0..1"),
        (lambda d: d["cross_class_suppression"].__setitem__("containment_overlap_ratio", True), "0..1"),
        (lambda d: d["cross_class_suppression"].__setitem__("min_established_track_frames", 0), ">= 1"),
        (lambda d: d["cross_class_suppression"].__setitem__("mature_track_lock_frames", 2), ">= 5"),
        (lambda d: d["cross_class_suppression"].__setitem__("track_grace_frames", -1), ">= 0"),
        (lambda d: d["cross_class_suppression"].__setitem__("class_pairs", "bad"), "must be a list"),
        (lambda d: d["cross_class_suppression"].__setitem__("class_pairs", [["person", "person"]]), "distinct"),
        (lambda d: d["cross_class_suppression"].__setitem__("class_pairs", [["person"]]), "two distinct"),
        (lambda d: d["cross_class_suppression"].__setitem__("class_pairs", [["person", "bicycle"]]), "unknown class"),
    ],
)
def test_load_postprocess_config_rejects_invalid_values(tmp_path: Path, mutator, pattern: str) -> None:
    repo_cfg = json.loads(
        (Path(__file__).resolve().parents[3] / "config" / "postprocess.yaml").read_text(encoding="utf-8")
    )
    mutator(repo_cfg)
    path = tmp_path / "postprocess.yaml"
    path.write_text(json.dumps(repo_cfg), encoding="utf-8")
    with pytest.raises(ValueError, match=pattern):
        load_postprocess_config(path, valid_class_names={"person", "moto", "car", "truck", "bus"})

