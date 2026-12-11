"""Detector interface and isolated Ultralytics adapter."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.shared.logging import get_logger

logger = get_logger(__name__)
Bbox = tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class Detection:
    """One model detection in xyxy coordinates."""

    bbox: Bbox
    confidence: float
    class_id: int
    class_name: str


class BaseDetector(ABC):
    """Interface implemented by frame detectors."""

    @abstractmethod
    def detect(self, frame: np.ndarray) -> list[Detection]:
        """Run inference for one BGR frame."""

    @abstractmethod
    def get_model_info(self) -> dict[str, Any]:
        """Return non-secret runtime model metadata."""


class UltralyticsDetector(BaseDetector):
    """Ultralytics adapter that receives class mapping from configuration."""

    def __init__(
        self,
        model_path: str,
        class_names: dict[int, str],
        confidence_threshold: float,
        iou_threshold: float,
        device: str,
        model_loader=None,
        inference_confidence_threshold: float | None = None,
    ) -> None:
        if model_loader is None:
            from app.detection.model_loader import load_yolo_model
            model_loader = load_yolo_model

        self.model_path = model_path
        self.class_names = dict(class_names)
        self.confidence_threshold = confidence_threshold
        self.inference_confidence_threshold = (
            confidence_threshold
            if inference_confidence_threshold is None
            else min(confidence_threshold, inference_confidence_threshold)
        )
        self.iou_threshold = iou_threshold
        self.device = device
        logger.info("Loading Ultralytics model from %s", model_path)
        self.model = model_loader(model_path)

    def detect(self, frame: np.ndarray) -> list[Detection]:
        """Convert Ultralytics results to stable Detection values."""

        results = self.model(
            frame,
            conf=self.inference_confidence_threshold,
            iou=self.iou_threshold,
            device=self.device,
            classes=sorted(self.class_names),
            verbose=False,
        )
        detections: list[Detection] = []
        for result in results:
            if result.boxes is None:
                continue
            for index in range(len(result.boxes)):
                bbox = result.boxes.xyxy[index].cpu().numpy()
                class_id = int(result.boxes.cls[index].cpu().item())
                if class_id not in self.class_names:
                    continue
                detections.append(
                    Detection(
                        bbox=tuple(float(value) for value in bbox),
                        confidence=float(result.boxes.conf[index].cpu().item()),
                        class_id=class_id,
                        class_name=self.class_names[class_id],
                    )
                )
        return detections

    def detect_arrays(self, frame: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Return arrays expected by the tracking adapter."""

        detections = self.detect(frame)
        if not detections:
            return (
                np.empty((0, 4), dtype=np.float32),
                np.empty((0,), dtype=np.float32),
                np.empty((0,), dtype=np.int64),
            )
        return (
            np.asarray([detection.bbox for detection in detections], dtype=np.float32),
            np.asarray([detection.confidence for detection in detections], dtype=np.float32),
            np.asarray([detection.class_id for detection in detections], dtype=np.int64),
        )

    def get_model_info(self) -> dict[str, Any]:
        """Return the configuration used by this adapter."""

        return {
            "model_path": self.model_path,
            "class_names": dict(self.class_names),
            "confidence_threshold": self.confidence_threshold,
            "iou_threshold": self.iou_threshold,
            "device": self.device,
        }
