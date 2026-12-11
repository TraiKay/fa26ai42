from __future__ import annotations

from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import Field, ValidationError, model_validator
from redis.exceptions import RedisError
from sqlalchemy import select

from fa26ai42_backend.api.dependencies import CurrentUser, DatabaseSession
from fa26ai42_backend.live_frames import (
    LiveFrameStore,
    LiveFrameUnavailable,
    resolve_live_frame_image,
    validate_live_frame,
)
from fa26ai42_backend.models import Camera
from fa26ai42_backend.behavior_contract import BehaviorKind
from fa26ai42_backend.schemas import ApiModel, LiveFrameResponse


router = APIRouter(prefix="/cameras", tags=["Live frame"])
LIVE_V2_SLOTS = 64


class LiveBehavior(ApiModel):
    occurrence_id: UUID
    kind: BehaviorKind
    roi_id: UUID | None
    people_count: int = Field(ge=1, le=500)
    person_track_ids: list[str] = Field(max_length=500)
    vehicle_track_id: str | None
    group_id: UUID | None
    observed_duration_ms: int = Field(ge=0)
    bbox: dict[Literal["x1", "y1", "x2", "y2"], float]


class LiveFrameV2(LiveFrameResponse):
    schema_version: Literal["2.0.0"]
    behaviors: list[LiveBehavior] = Field(max_length=500)

    @model_validator(mode="after")
    def validate_live_behaviors(self):
        prefix = f"{self.camera_session_id}:"
        for row in self.behaviors:
            values = row.bbox
            if (set(values) != {"x1", "y1", "x2", "y2"}
                or not 0 <= values["x1"] < values["x2"] <= self.source.width
                or not 0 <= values["y1"] < values["y2"] <= self.source.height
                or len(set(row.person_track_ids)) != row.people_count
                or any(not track.startswith(prefix) for track in row.person_track_ids)
                or (row.vehicle_track_id is not None and not row.vehicle_track_id.startswith(prefix))):
                raise ValueError("Dữ liệu hành vi không hợp lệ cho frame")
        if self.image_path != live_v2_path(self.camera_id, self.frame_sequence):
            raise ValueError("Đường dẫn ảnh không thuộc frame")
        return self


def live_v2_path(camera_id: UUID, sequence: int) -> str:
    return f"live-v2/{camera_id}/{sequence % LIVE_V2_SLOTS}.jpg"


def require_camera(session: DatabaseSession, camera_id: UUID) -> None:
    exists = session.scalar(
        select(Camera.id).where(
            Camera.public_id == camera_id,
            Camera.deleted_at.is_(None),
        )
    )
    if exists is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy camera")


def current_frame(request: Request, camera_id: UUID) -> LiveFrameResponse | None:
    store: LiveFrameStore = request.app.state.live_frame_store
    try:
        return validate_live_frame(store.get(camera_id), camera_id)
    except LiveFrameUnavailable:
        raise HTTPException(
            status_code=503, detail="Live frame tạm thời không khả dụng"
        ) from None


def _live_image_exists(request: Request, image_path: str) -> bool:
    """Return True when the resolved live-frame JPEG exists on disk."""
    media_root: Path = request.app.state.settings.media_root
    try:
        resolved = resolve_live_frame_image(media_root, image_path)
    except LiveFrameUnavailable:
        raise HTTPException(
            status_code=503, detail="Live frame tạm thời không khả dụng"
        ) from None
    return resolved.is_file()


@router.get(
    "/{camera_id}/live-frame",
    response_model=LiveFrameResponse,
    responses={204: {"description": "Camera chưa có live frame"}},
)
def read_live_frame(
    camera_id: UUID,
    request: Request,
    session: DatabaseSession,
    current_user: CurrentUser,
) -> LiveFrameResponse | Response:
    del current_user
    require_camera(session, camera_id)
    frame = current_frame(request, camera_id)
    if frame is None or not _live_image_exists(request, frame.image_path):
        return Response(status_code=204)
    return frame


@router.get("/{camera_id}/live-frame/image")
def read_live_frame_image(
    camera_id: UUID,
    request: Request,
    session: DatabaseSession,
    current_user: CurrentUser,
    frame_sequence: int = Query(ge=0),
) -> FileResponse:
    del current_user
    require_camera(session, camera_id)
    frame = current_frame(request, camera_id)
    if frame is None or frame.frame_sequence != frame_sequence:
        raise HTTPException(status_code=404, detail="Không tìm thấy live frame")
    media_root: Path = request.app.state.settings.media_root
    try:
        image_path = resolve_live_frame_image(media_root, frame.image_path)
    except LiveFrameUnavailable:
        raise HTTPException(
            status_code=503, detail="Live frame tạm thời không khả dụng"
        ) from None
    if not image_path.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh live frame")
    return FileResponse(
        image_path,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/{camera_id}/live-frame-v2", response_model=LiveFrameV2, responses={204: {"description": "Chưa có frame v2"}})
def read_live_frame_v2(camera_id: UUID, request: Request, session: DatabaseSession, current_user: CurrentUser):
    del current_user
    require_camera(session, camera_id)
    prefix = request.app.state.settings.redis_live_frame_prefix
    try:
        raw = request.app.state.live_redis.get(f"{prefix}-v2:{camera_id}")
        if raw is None:
            return Response(status_code=204, headers={"Cache-Control": "no-store"})
        frame = LiveFrameV2.model_validate_json(raw)
        if frame.camera_id != camera_id:
            raise ValueError("Camera mismatch")
    except (RedisError, ValidationError, ValueError):
        raise HTTPException(503, "Live frame v2 tạm thời không khả dụng") from None
    if not _live_image_exists(request, frame.image_path):
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
    return frame


@router.get("/{camera_id}/live-frame-v2/image")
def read_live_image_v2(camera_id: UUID, request: Request, session: DatabaseSession, current_user: CurrentUser,
                       camera_session_id: UUID, frame_sequence: int = Query(ge=0, le=2**63-1)):
    del current_user
    require_camera(session, camera_id)
    root = request.app.state.settings.media_root
    marker = f"{camera_session_id}:{frame_sequence}".encode("ascii")
    expected = b"\xff\xd8\xff\xfe" + (len(marker)+2).to_bytes(2, "big") + marker
    try:
        path = resolve_live_frame_image(root, live_v2_path(camera_id, frame_sequence))
        with path.open("rb") as handle:
            data = handle.read(16 * 1024 * 1024 + 1)
    except (OSError, LiveFrameUnavailable):
        raise HTTPException(404, "Không tìm thấy ảnh của frame") from None
    if not data.startswith(expected) or not data.endswith(b"\xff\xd9") or len(data) > 16 * 1024 * 1024:
        raise HTTPException(404, "Ảnh của frame đã hết hạn")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
