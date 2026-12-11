from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response, status
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from fa26ai42_backend.api.dependencies import AdminUser, CurrentUser, DatabaseSession
from fa26ai42_backend.models import Camera
from fa26ai42_backend.schemas import (
    CameraCreate,
    CameraMediaSourcesResponse,
    CameraResponse,
    CameraUpdate,
)
from fa26ai42_backend.storage_service import (
    list_camera_media_sources,
    verify_camera_media_source_exists,
)


router = APIRouter(prefix="/cameras", tags=["Camera"])


def get_camera_or_404(session: DatabaseSession, public_id: UUID) -> Camera:
    camera = session.scalar(
        select(Camera).where(Camera.public_id == public_id, Camera.deleted_at.is_(None))
    )
    if camera is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy camera")
    return camera


def clear_camera_live_frames(request: Request, camera_id: UUID) -> None:
    """Remove stale Redis live-frame keys after camera lifecycle or source changes."""
    live_redis = getattr(request.app.state, "live_redis", None)
    if live_redis is None or not hasattr(live_redis, "delete"):
        return
    prefix = request.app.state.settings.redis_live_frame_prefix
    try:
        live_redis.delete(f"{prefix}:{camera_id}", f"{prefix}-v2:{camera_id}")
    except RedisError:
        return


def commit_camera(session: DatabaseSession, camera: Camera) -> Camera:
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Tên camera đã tồn tại") from None
    session.refresh(camera)
    return camera


@router.get("", response_model=list[CameraResponse])
def list_cameras(session: DatabaseSession, current_user: CurrentUser) -> list[Camera]:
    del current_user
    return list(
        session.scalars(
            select(Camera).where(Camera.deleted_at.is_(None)).order_by(Camera.id).limit(200)
        )
    )


@router.get("/media-sources", response_model=CameraMediaSourcesResponse)
def list_camera_sources(request: Request, admin: AdminUser) -> dict[str, Any]:
    del admin
    return list_camera_media_sources(
        request.app.state.settings.media_root,
        request.app.state.media_rpc_client,
    )


@router.get("/{public_id}", response_model=CameraResponse)
def read_camera(public_id: UUID, session: DatabaseSession, current_user: CurrentUser) -> Camera:
    del current_user
    return get_camera_or_404(session, public_id)


@router.post("", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
def create_camera(request: Request, body: CameraCreate, session: DatabaseSession, admin: AdminUser) -> Camera:
    del admin
    if body.source_type == "file":
        verify_camera_media_source_exists(
            redis=request.app.state.live_redis,
            rpc=request.app.state.media_rpc_client,
            app_env=request.app.state.settings.app_env,
            source_uri=body.source_uri,
        )
    camera = Camera(**body.model_dump())
    session.add(camera)
    return commit_camera(session, camera)


@router.patch("/{public_id}", response_model=CameraResponse)
def update_camera(
    public_id: UUID,
    request: Request,
    body: CameraUpdate,
    session: DatabaseSession,
    admin: AdminUser,
) -> Camera:
    del admin
    camera = get_camera_or_404(session, public_id)
    merged = CameraCreate.model_validate(
        {
            "name": camera.name,
            "source_type": camera.source_type,
            "source_uri": camera.source_uri,
            "secret_ref": camera.secret_ref,
            "enabled": camera.enabled,
            **body.model_dump(exclude_unset=True),
        }
    )
    fields = body.model_fields_set
    source_updated = "source_uri" in fields or ("source_type" in fields and camera.source_type != merged.source_type)
    if merged.source_type == "file" and source_updated:
        verify_camera_media_source_exists(
            redis=request.app.state.live_redis,
            rpc=request.app.state.media_rpc_client,
            app_env=request.app.state.settings.app_env,
            source_uri=merged.source_uri,
        )
    previous_enabled = camera.enabled
    for field, value in merged.model_dump().items():
        setattr(camera, field, value)
    saved = commit_camera(session, camera)
    if previous_enabled != saved.enabled or source_updated:
        clear_camera_live_frames(request, public_id)
    return saved


@router.delete("/{public_id}", status_code=status.HTTP_204_NO_CONTENT)
def soft_delete_camera(
    public_id: UUID,
    request: Request,
    session: DatabaseSession,
    admin: AdminUser,
) -> Response:
    del admin
    camera = get_camera_or_404(session, public_id)
    camera.deleted_at = datetime.now(UTC)
    camera.enabled = False
    session.commit()
    clear_camera_live_frames(request, public_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
