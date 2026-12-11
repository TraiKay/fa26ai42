"""Typed loader for detection post-processing rules."""

from __future__ import annotations

import json
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
POSTPROCESS_CONFIG_REL = Path("config") / "postprocess.yaml"

_SUPPRESSION_KEYS = frozenset({
    "enabled",
    "class_pairs",
    "same_box_iou_threshold",
    "containment_overlap_ratio",
    "track_match_iou_threshold",
    "track_match_overlap_ratio",
    "min_established_track_frames",
    "mature_track_lock_frames",
    "track_grace_frames",
    "relabel_single_class_flips",
    "class_aware_tracking",
    "containment_exempt_min_confidence",
})


@dataclass(frozen=True, slots=True)
class CrossClassSuppressionConfig:
    """Configuration for track-aware cross-class overlap suppression."""

    enabled: bool
    class_pairs: tuple[frozenset[str], ...]
    same_box_iou_threshold: float
    containment_overlap_ratio: float
    track_match_iou_threshold: float
    track_match_overlap_ratio: float
    min_established_track_frames: int
    mature_track_lock_frames: int
    track_grace_frames: int
    relabel_single_class_flips: bool
    class_aware_tracking: bool = False
    containment_exempt_min_confidence: tuple[tuple[str, str, float], ...] = ()

    def containment_exempt_confidence(self, candidate_class: str, existing_class: str) -> float | None:
        """Return minimum candidate confidence preserving a contained detection against existing_class."""

        for cand, existing, minimum in self.containment_exempt_min_confidence:
            if cand == candidate_class and existing == existing_class:
                return minimum
        return None


@dataclass(frozen=True, slots=True)
class PostprocessConfig:
    """Typed post-processing policy loaded from config/postprocess.yaml."""

    schema_version: str
    cross_class_suppression: CrossClassSuppressionConfig


def _validate_ratio(value: Any, name: str) -> float:
    if type(value) not in (int, float) or not isfinite(value) or not 0.0 <= float(value) <= 1.0:
        raise ValueError(f"{name} must be in 0..1")
    return float(value)


def _validate_int(value: Any, name: str, *, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return value


def _parse_class_pairs(raw: Any, valid_class_names: set[str] | None) -> tuple[frozenset[str], ...]:
    if not isinstance(raw, list):
        raise ValueError("class_pairs must be a list of two-class pairs")
    pairs: list[frozenset[str]] = []
    seen: set[frozenset[str]] = set()
    for item in raw:
        if (
            not isinstance(item, list)
            or len(item) != 2
            or not all(isinstance(name, str) and name.strip() for name in item)
        ):
            raise ValueError("each class_pairs entry must contain two distinct non-empty class names")
        left, right = item[0].strip(), item[1].strip()
        if left == right:
            raise ValueError("each class_pairs entry must contain two distinct class names")
        if valid_class_names is not None and not {left, right}.issubset(valid_class_names):
            raise ValueError(f"class_pairs references unknown class: {left}, {right}")
        pair = frozenset((left, right))
        if pair not in seen:
            seen.add(pair)
            pairs.append(pair)
    return tuple(pairs)


def _parse_containment_exemptions(
    raw: Any,
    valid_class_names: set[str] | None,
) -> tuple[tuple[str, str, float], ...]:
    if not isinstance(raw, dict):
        raise ValueError("containment_exempt_min_confidence must be a mapping")
    parsed: list[tuple[str, str, float]] = []
    for pair_key, threshold in sorted(raw.items()):
        if not isinstance(pair_key, str) or ":" not in pair_key:
            raise ValueError("containment_exempt_min_confidence keys must use '<candidate>:<existing>'")
        parts = [part.strip() for part in pair_key.split(":")]
        if len(parts) != 2 or not parts[0] or not parts[1] or parts[0] == parts[1]:
            raise ValueError("containment_exempt_min_confidence keys must name two distinct classes")
        if valid_class_names is not None and not set(parts).issubset(valid_class_names):
            raise ValueError(f"containment_exempt_min_confidence references unknown class: {pair_key}")
        parsed.append((parts[0], parts[1], _validate_ratio(threshold, f"containment_exempt_min_confidence[{pair_key}]")))
    return tuple(parsed)


def resolve_postprocess_config_path(root_or_path: str | Path) -> Path:
    """Resolve either an explicit config file path or `<root>/config/postprocess.yaml`."""

    target = Path(root_or_path)
    if target.is_file() or target.suffix in {".yaml", ".yml", ".json"}:
        return target
    candidate = target / POSTPROCESS_CONFIG_REL
    if candidate.exists():
        return candidate
    return REPO_ROOT / POSTPROCESS_CONFIG_REL


def load_postprocess_config(
    root_or_path: str | Path,
    *,
    valid_class_names: set[str] | None = None,
) -> PostprocessConfig:
    """Load and validate post-processing configuration from config/postprocess.yaml."""

    config_path = resolve_postprocess_config_path(root_or_path)
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise FileNotFoundError(f"Postprocess config not found: {config_path}") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"Postprocess config is not JSON-compatible YAML: {config_path}") from error

    if not isinstance(data, dict) or data.get("schema_version") != "1.0.0":
        raise ValueError("unsupported postprocess config schema_version")
    if set(data) != {"schema_version", "cross_class_suppression"}:
        raise ValueError("unexpected top-level keys in postprocess config")

    raw_supp = data.get("cross_class_suppression")
    if not isinstance(raw_supp, dict) or set(raw_supp) != _SUPPRESSION_KEYS:
        raise ValueError("cross_class_suppression must define all required keys")
    if type(raw_supp["enabled"]) is not bool:
        raise ValueError("cross_class_suppression.enabled must be a boolean")
    if type(raw_supp["relabel_single_class_flips"]) is not bool:
        raise ValueError("relabel_single_class_flips must be a boolean")
    if type(raw_supp["class_aware_tracking"]) is not bool:
        raise ValueError("class_aware_tracking must be a boolean")

    min_established = _validate_int(
        raw_supp["min_established_track_frames"], "min_established_track_frames", minimum=1
    )
    mature_lock = _validate_int(
        raw_supp["mature_track_lock_frames"], "mature_track_lock_frames", minimum=min_established
    )
    grace_frames = _validate_int(raw_supp["track_grace_frames"], "track_grace_frames", minimum=0)

    suppression = CrossClassSuppressionConfig(
        enabled=raw_supp["enabled"],
        class_pairs=_parse_class_pairs(raw_supp["class_pairs"], valid_class_names),
        same_box_iou_threshold=_validate_ratio(
            raw_supp["same_box_iou_threshold"], "same_box_iou_threshold"
        ),
        containment_overlap_ratio=_validate_ratio(
            raw_supp["containment_overlap_ratio"], "containment_overlap_ratio"
        ),
        track_match_iou_threshold=_validate_ratio(
            raw_supp["track_match_iou_threshold"], "track_match_iou_threshold"
        ),
        track_match_overlap_ratio=_validate_ratio(
            raw_supp["track_match_overlap_ratio"], "track_match_overlap_ratio"
        ),
        min_established_track_frames=min_established,
        mature_track_lock_frames=mature_lock,
        track_grace_frames=grace_frames,
        relabel_single_class_flips=raw_supp["relabel_single_class_flips"],
        class_aware_tracking=raw_supp["class_aware_tracking"],
        containment_exempt_min_confidence=_parse_containment_exemptions(
            raw_supp["containment_exempt_min_confidence"],
            valid_class_names,
        ),
    )
    return PostprocessConfig(schema_version="1.0.0", cross_class_suppression=suppression)

