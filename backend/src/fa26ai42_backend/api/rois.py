from __future__ import annotations

from datetime import UTC, datetime
import hashlib
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from fa26ai42_backend.api.cameras import get_camera_or_404
from fa26ai42_backend.api.dependencies import AdminUser, CurrentUser, DatabaseSession
from fa26ai42_backend.models import Camera, Roi
from fa26ai42_backend.schemas import RoiCreate, RoiResponse, RoiUpdate


router = APIRouter(tags=["ROI"])


def _lock_config_scope(session: DatabaseSession) -> None:
    session.execute(
        text("SELECT pg_advisory_xact_lock(:key)").bindparams(
            key=int.from_bytes(hashlib.sha256(b"config-revisions").digest()[:8], "big", signed=True)
        )
    )


def get_roi_or_404(session: DatabaseSession, public_id: UUID) -> Roi:
    roi = session.scalar(
        select(Roi).where(Roi.public_id == public_id, Roi.deleted_at.is_(None))
    )
    if roi is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy ROI")
    return roi


def roi_response(roi: Roi, camera: Camera) -> RoiResponse:
    return RoiResponse(
        public_id=roi.public_id,
        camera_public_id=camera.public_id,
        name=roi.name,
        rule_type=roi.rule_type,
        polygon=roi.polygon,
        coordinate_space=roi.coordinate_space,
        groups_watched=roi.groups_watched,
        groups_forbidden=roi.groups_forbidden,
        rule_parameters=roi.rule_parameters,
        enabled=roi.enabled,
        revision=roi.revision,
        created_at=roi.created_at,
        updated_at=roi.updated_at,
    )


def commit_roi(session: DatabaseSession, roi: Roi, camera: Camera) -> RoiResponse:
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Tên ROI đã tồn tại trong camera") from None
    session.refresh(roi)
    return roi_response(roi, camera)


@router.get("/cameras/{camera_public_id}/rois", response_model=list[RoiResponse])
def list_rois(
    camera_public_id: UUID,
    session: DatabaseSession,
    current_user: CurrentUser,
) -> list[RoiResponse]:
    del current_user
    camera = get_camera_or_404(session, camera_public_id)
    rois = session.scalars(
        select(Roi)
        .where(Roi.camera_id == camera.id, Roi.deleted_at.is_(None), Roi.system_rule.is_(None))
        .order_by(Roi.id)
        .limit(200)
    )
    return [roi_response(roi, camera) for roi in rois]


@router.post(
    "/cameras/{camera_public_id}/rois",
    response_model=RoiResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_roi(
    camera_public_id: UUID,
    body: RoiCreate,
    session: DatabaseSession,
    admin: AdminUser,
) -> RoiResponse:
    del admin
    _lock_config_scope(session)
    camera = get_camera_or_404(session, camera_public_id)
    roi = Roi(camera_id=camera.id, **body.model_dump(mode="json"))
    session.add(roi)
    return commit_roi(session, roi, camera)


@router.patch("/rois/{public_id}", response_model=RoiResponse)
def update_roi(
    public_id: UUID,
    body: RoiUpdate,
    session: DatabaseSession,
    admin: AdminUser,
) -> RoiResponse:
    del admin
    _lock_config_scope(session)
    roi = get_roi_or_404(session, public_id)
    if roi.system_rule is not None:
        raise HTTPException(status_code=409, detail="Không được chỉnh sửa ROI toàn khung do hệ thống quản lý")
    camera = session.get(Camera, roi.camera_id)
    assert camera is not None
    merged = RoiCreate.model_validate(
        {
            "name": roi.name,
            "rule_type": roi.rule_type,
            "polygon": roi.polygon,
            "coordinate_space": roi.coordinate_space,
            "groups_watched": roi.groups_watched,
            "groups_forbidden": roi.groups_forbidden,
            "rule_parameters": roi.rule_parameters,
            "enabled": roi.enabled,
            **body.model_dump(exclude_unset=True),
        }
    )
    for field, value in merged.model_dump(mode="json").items():
        setattr(roi, field, value)
    roi.revision += 1
    return commit_roi(session, roi, camera)


@router.delete("/rois/{public_id}", status_code=status.HTTP_204_NO_CONTENT)
def soft_delete_roi(
    public_id: UUID,
    session: DatabaseSession,
    admin: AdminUser,
) -> Response:
    del admin
    _lock_config_scope(session)
    roi = get_roi_or_404(session, public_id)
    if roi.system_rule is not None:
        raise HTTPException(status_code=409, detail="Không được xóa ROI toàn khung do hệ thống quản lý")
    roi.deleted_at = datetime.now(UTC)
    roi.enabled = False
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
