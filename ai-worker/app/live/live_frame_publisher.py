"""Publish bounded-rate latest JPEGs and live-frame metadata."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, Protocol
from uuid import UUID

import cv2
import numpy as np

from app.pipeline import PipelineFrameResult
from app.policy_runtime import redis_supports_ttl
from app.tracking.track_state_manager import SemanticEntity, TrackSnapshot


class RedisWriter(Protocol):
    def set(self, key: str, value: str, *args: Any, **kwargs: Any) -> object: ...


class LiveFramePublishError(RuntimeError):
    """Raised when a live frame cannot be persisted or announced."""


@dataclass(frozen=True, slots=True)
class LiveFramePublisherConfig:
    media_root: Path
    redis_key_prefix: str
    max_publish_fps: float
    jpeg_quality: int
    ttl_seconds: int = 30

    def __post_init__(self) -> None:
        if not self.redis_key_prefix:
            raise ValueError("redis_key_prefix cannot be empty")
        if self.max_publish_fps <= 0:
            raise ValueError("max_publish_fps must be positive")
        if not 1 <= self.jpeg_quality <= 100:
            raise ValueError("jpeg_quality must be in 1..100")
        if self.ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")

    @classmethod
    def from_environment(
        cls,
        environment: Mapping[str, str] | None = None,
    ) -> LiveFramePublisherConfig:
        """Load technical publication settings without changing the AI contract."""

        values = os.environ if environment is None else environment
        return cls(
            media_root=Path(values.get("MEDIA_ROOT", "media")),
            redis_key_prefix=values.get(
                "REDIS_LIVE_FRAME_PREFIX", "live-frame-v1"
            ),
            max_publish_fps=float(
                values.get("LIVE_FRAME_MAX_PUBLISH_FPS", "5")
            ),
            jpeg_quality=int(values.get("LIVE_FRAME_JPEG_QUALITY", "90")),
            ttl_seconds=int(values.get("LIVE_FRAME_TTL_SECONDS", "30")),
        )


@dataclass(frozen=True, slots=True)
class LiveFramePublishResult:
    image_path: Path
    redis_key: str
    metadata: dict[str, Any]


def _clip(value: float, maximum: int) -> float:
    return min(float(maximum), max(0.0, float(value)))


def _object_metadata(
    entity: SemanticEntity,
    track: TrackSnapshot,
    *,
    camera_session_id: UUID,
    width: int,
    height: int,
) -> dict[str, Any]:
    if not 0 <= entity.confidence <= 1:
        raise LiveFramePublishError("Live frame object confidence is invalid")
    x1, y1, x2, y2 = entity.bbox
    clipped_bbox = {
        "x1": _clip(x1, width),
        "y1": _clip(y1, height),
        "x2": _clip(x2, width),
        "y2": _clip(y2, height),
    }
    if (
        clipped_bbox["x2"] < clipped_bbox["x1"]
        or clipped_bbox["y2"] < clipped_bbox["y1"]
    ):
        raise LiveFramePublishError("Live frame object bbox is invalid")
    return {
        "canonical_track_id": f"{camera_session_id}:{entity.canonical_id}",
        "class_id": track.stable_class_id,
        "class_name": track.stable_class_name,
        "group": track.group,
        "semantic_class": (
            "person_moto" if entity.semantic_class == "person_moto" else None
        ),
        "confidence": float(entity.confidence),
        "bbox": clipped_bbox,
        "foot_point": {
            "x": _clip(entity.foot_point[0], width),
            "y": _clip(entity.foot_point[1], height),
        },
    }


class LiveFramePublisher:
    """Write one latest JPEG per camera and publish JSON metadata to Redis."""

    def __init__(
        self,
        redis: RedisWriter,
        config: LiveFramePublisherConfig,
        *,
        camera_id: UUID,
        camera_session_id: UUID,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._redis = redis
        self._config = config
        self._camera_id = camera_id
        self._camera_session_id = camera_session_id
        self._clock = clock
        self._minimum_interval = 1.0 / config.max_publish_fps
        self._last_published_at: float | None = None
        self._last_frame_sequence: int | None = None

    def publish(
        self,
        frame: np.ndarray,
        pipeline_result: PipelineFrameResult,
        *,
        captured_at: datetime,
    ) -> LiveFramePublishResult | None:
        """Publish a frame, or return ``None`` when the rate limit drops it."""

        if frame.ndim not in {2, 3} or frame.shape[0] < 1 or frame.shape[1] < 1:
            raise ValueError("frame must have positive width and height")
        if captured_at.tzinfo is None or captured_at.utcoffset() is None:
            raise ValueError("captured_at must be timezone-aware")
        if pipeline_result.frame_number < 0:
            raise ValueError("frame_sequence cannot be negative")
        if (
            self._last_frame_sequence is not None
            and pipeline_result.frame_number <= self._last_frame_sequence
        ):
            raise ValueError("frame_sequence must increase monotonically")

        now = self._clock()
        if (
            self._last_published_at is not None
            and now + 1e-9 < self._last_published_at + self._minimum_interval
        ):
            return None

        height, width = frame.shape[:2]
        tracks = {
            track.canonical_id: track for track in pipeline_result.state.tracks
        }
        objects: list[dict[str, Any]] = []
        for entity in pipeline_result.state.entities[:500]:
            track = tracks.get(entity.canonical_id)
            if track is None:
                raise LiveFramePublishError(
                    "Semantic entity has no base track snapshot"
                )
            objects.append(
                _object_metadata(
                    entity,
                    track,
                    camera_session_id=self._camera_session_id,
                    width=width,
                    height=height,
                )
            )

        relative_path = PurePosixPath(
            "live", str(self._camera_id), "latest.jpg"
        )
        image_path = self._config.media_root.joinpath(*relative_path.parts)
        self._write_jpeg(image_path, frame)

        metadata: dict[str, Any] = {
            "schema_version": "1.0.0",
            "camera_id": str(self._camera_id),
            "camera_session_id": str(self._camera_session_id),
            "frame_sequence": pipeline_result.frame_number,
            "captured_at": captured_at.astimezone(UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "source": {"width": width, "height": height},
            "image_path": relative_path.as_posix(),
            "objects": objects,
        }
        redis_key = f"{self._config.redis_key_prefix}:{self._camera_id}"
        serialized = json.dumps(
            metadata,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        try:
            if redis_supports_ttl(self._redis):
                accepted = self._redis.set(
                    redis_key,
                    serialized,
                    ex=self._config.ttl_seconds,
                )
            else:
                accepted = self._redis.set(redis_key, serialized)
            if accepted is False:
                raise RuntimeError("Redis rejected live frame metadata")
        except Exception as error:
            raise LiveFramePublishError(
                "Không thể publish live frame metadata lên Redis"
            ) from error
        self._last_published_at = now
        self._last_frame_sequence = pipeline_result.frame_number
        return LiveFramePublishResult(image_path, redis_key, metadata)

    def _write_jpeg(self, image_path: Path, frame: np.ndarray) -> None:
        success, encoded = cv2.imencode(
            ".jpg",
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, self._config.jpeg_quality],
        )
        if not success or encoded is None:
            raise LiveFramePublishError("Không thể mã hóa JPEG live frame")
        temporary_path = image_path.with_suffix(".tmp.jpg")
        try:
            image_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path.write_bytes(encoded.tobytes())
            os.replace(temporary_path, image_path)
        except OSError as error:
            raise LiveFramePublishError("Không thể ghi JPEG live frame") from error
