from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any, Protocol
from uuid import UUID

from pydantic import ValidationError
from redis import Redis
from redis.exceptions import RedisError

from fa26ai42_backend.schemas import LiveFrameResponse


class LiveFrameUnavailable(RuntimeError):
    pass


class LiveFrameStore(Protocol):
    def get(self, camera_id: UUID) -> dict[str, Any] | LiveFrameResponse | None: ...


class RedisLiveFrameStore:
    def __init__(self, redis: Redis, key_prefix: str) -> None:
        self._redis = redis
        self._key_prefix = key_prefix

    def get(self, camera_id: UUID) -> LiveFrameResponse | None:
        try:
            raw_value = self._redis.get(f"{self._key_prefix}:{camera_id}")
        except RedisError as exc:
            raise LiveFrameUnavailable("Không thể đọc live frame") from exc
        if raw_value is None:
            return None
        if isinstance(raw_value, bytes):
            raw_value = raw_value.decode("utf-8")
        try:
            payload = json.loads(raw_value)
            return LiveFrameResponse.model_validate(payload)
        except (json.JSONDecodeError, TypeError, ValidationError) as exc:
            raise LiveFrameUnavailable("Live frame metadata không hợp lệ") from exc


def validate_live_frame(
    value: dict[str, Any] | LiveFrameResponse | None,
    camera_id: UUID,
) -> LiveFrameResponse | None:
    if value is None:
        return None
    try:
        frame = LiveFrameResponse.model_validate(value)
    except ValidationError as exc:
        raise LiveFrameUnavailable("Live frame metadata không hợp lệ") from exc
    if frame.camera_id != camera_id:
        raise LiveFrameUnavailable("Live frame không thuộc camera được yêu cầu")
    return frame


def resolve_live_frame_image(media_root: Path, image_path: str) -> Path:
    relative = PurePosixPath(image_path)
    if (
        relative.is_absolute()
        or "\\" in image_path
        or ":" in image_path
        or ".." in relative.parts
        or image_path.startswith("~")
        or relative.suffix.lower() not in {".jpg", ".jpeg"}
    ):
        raise LiveFrameUnavailable("Đường dẫn live frame không hợp lệ")
    root = media_root.resolve()
    candidate = root.joinpath(*relative.parts).resolve()
    if not candidate.is_relative_to(root):
        raise LiveFrameUnavailable("Đường dẫn live frame nằm ngoài media root")
    return candidate
