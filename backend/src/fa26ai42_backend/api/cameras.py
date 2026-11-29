from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from fa26ai42_backend.api.dependencies import AdminUser, CurrentUser, DatabaseSession
from fa26ai42_backend.models import Camera
from fa26ai42_backend.schemas import CameraCreate, CameraResponse, CameraUpdate


router = APIRouter(prefix="/cameras", tags=["Camera"])


def get_camera_or_404(session: DatabaseSession, public_id: UUID) -> Camera:
    camera = session.scalar(
        select(Camera).where(Camera.public_id == public_id, Camera.deleted_at.is_(None))
    )
    if camera is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy camera")
    return camera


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


@router.get("/{public_id}", response_model=CameraResponse)
def read_camera(public_id: UUID, session: DatabaseSession, current_user: CurrentUser) -> Camera:
    del current_user
    return get_camera_or_404(session, public_id)


@router.post("", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
def create_camera(body: CameraCreate, session: DatabaseSession, admin: AdminUser) -> Camera:
    del admin
    camera = Camera(**body.model_dump())
    session.add(camera)
    return commit_camera(session, camera)


@router.patch("/{public_id}", response_model=CameraResponse)
def update_camera(
    public_id: UUID,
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
    for field, value in merged.model_dump().items():
        setattr(camera, field, value)
    return commit_camera(session, camera)


@router.delete("/{public_id}", status_code=status.HTTP_204_NO_CONTENT)
def soft_delete_camera(
    public_id: UUID,
    session: DatabaseSession,
    admin: AdminUser,
) -> Response:
    del admin
    camera = get_camera_or_404(session, public_id)
    camera.deleted_at = datetime.now(UTC)
    camera.enabled = False
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
