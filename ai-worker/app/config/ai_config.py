"""Typed loader for the JSON-compatible AI YAML contract."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class ModelCandidateConfig:
    name: str
    path: str | None
    enabled: bool
    verified: bool


@dataclass(frozen=True, slots=True)
class ClassConfig:
    id: int
    name: str
    group: str


@dataclass(frozen=True, slots=True)
class DetectorConfig:
    confidence_threshold: float
    iou_threshold: float
    device: str


@dataclass(frozen=True, slots=True)
class TrackerConfig:
    type: str
    track_high_threshold: float
    track_low_threshold: float
    new_track_threshold: float
    track_buffer_frames: int
    match_threshold: float
    class_vote_window: int
    id_recovery_window_frames: int
    id_recovery_iou_threshold: float
    id_recovery_distance_pixels: float


@dataclass(frozen=True, slots=True)
class PersonMotoAssociationConfig:
    enabled: bool
    max_distance_pixels: float
    minimum_overlap_ratio: float
    confirmation_frames: int
    release_frames: int


@dataclass(frozen=True, slots=True)
class AssociationConfig:
    person_moto: PersonMotoAssociationConfig


@dataclass(frozen=True, slots=True)
class VideoConfig:
    latest_frame_only: bool
    reconnect_enabled: bool
    reconnect_initial_delay_seconds: float
    reconnect_max_delay_seconds: float
    reconnect_backoff_multiplier: float


@dataclass(frozen=True, slots=True)
class AIConfig:
    schema_version: str
    model_chain: tuple[ModelCandidateConfig, ...]
    classes: tuple[ClassConfig, ...]
    detector: DetectorConfig
    tracker: TrackerConfig
    association: AssociationConfig
    video: VideoConfig

    @property
    def class_names(self) -> dict[int, str]:
        return {class_config.id: class_config.name for class_config in self.classes}

    @property
    def class_groups(self) -> dict[int, str]:
        return {class_config.id: class_config.group for class_config in self.classes}


def _require_mapping(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"{key} must be an object")
    return value


def load_ai_config(path: str | Path) -> AIConfig:
    """Load and validate the typed portion of AI config version 1."""

    config_path = Path(path)
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise FileNotFoundError(f"AI config not found: {config_path}") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"AI config is not JSON-compatible YAML: {config_path}") from error

    if data.get("schema_version") != "1.1.0":
        raise ValueError("unsupported AI config schema_version")

    model_chain_data = data.get("model_chain")
    classes_data = data.get("classes")
    if not isinstance(model_chain_data, list) or not model_chain_data:
        raise ValueError("model_chain must be a non-empty array")
    if not isinstance(classes_data, list) or not classes_data:
        raise ValueError("classes must be a non-empty array")

    model_chain = tuple(ModelCandidateConfig(**candidate) for candidate in model_chain_data)
    classes = tuple(ClassConfig(**class_data) for class_data in classes_data)
    class_ids = [class_config.id for class_config in classes]
    class_names = [class_config.name for class_config in classes]
    if len(class_ids) != len(set(class_ids)):
        raise ValueError("class IDs must be unique")
    if len(class_names) != len(set(class_names)):
        raise ValueError("class names must be unique")
    if sorted(class_ids) != list(range(len(class_ids))):
        raise ValueError("class IDs must be contiguous from zero")

    detector_data = _require_mapping(data, "detector")
    tracker_data = _require_mapping(data, "tracker")
    association_data = _require_mapping(data, "association")
    person_moto_data = _require_mapping(association_data, "person_moto")
    video_data = _require_mapping(data, "video")
    detector = DetectorConfig(**detector_data)
    tracker = TrackerConfig(**tracker_data)
    association = AssociationConfig(
        person_moto=PersonMotoAssociationConfig(**person_moto_data),
    )
    video = VideoConfig(**video_data)

    if not 0 <= detector.confidence_threshold <= 1:
        raise ValueError("confidence_threshold must be in 0..1")
    if not 0 <= detector.iou_threshold <= 1:
        raise ValueError("iou_threshold must be in 0..1")
    if tracker.track_low_threshold > tracker.track_high_threshold:
        raise ValueError("track_low_threshold cannot exceed track_high_threshold")
    if not 0 <= tracker.id_recovery_iou_threshold <= 1:
        raise ValueError("id_recovery_iou_threshold must be in 0..1")
    if tracker.id_recovery_distance_pixels < 0:
        raise ValueError("id_recovery_distance_pixels cannot be negative")
    if not 0 <= association.person_moto.minimum_overlap_ratio <= 1:
        raise ValueError("minimum_overlap_ratio must be in 0..1")
    if association.person_moto.max_distance_pixels < 0:
        raise ValueError("max_distance_pixels cannot be negative")
    if association.person_moto.confirmation_frames < 1:
        raise ValueError("confirmation_frames must be positive")
    if association.person_moto.release_frames < 1:
        raise ValueError("release_frames must be positive")
    if video.reconnect_initial_delay_seconds > video.reconnect_max_delay_seconds:
        raise ValueError("initial reconnect delay cannot exceed maximum delay")

    return AIConfig(
        schema_version=data["schema_version"],
        model_chain=model_chain,
        classes=classes,
        detector=detector,
        tracker=tracker,
        association=association,
        video=video,
    )


def resolve_device(configured: str, cuda_available: bool) -> str:
    """Resolve the config-owned device without importing PyTorch here."""

    if configured == "auto":
        return "cuda:0" if cuda_available else "cpu"
    if configured.startswith("cuda") and not cuda_available:
        raise RuntimeError(f"configured device {configured} but CUDA is unavailable")
    return configured
