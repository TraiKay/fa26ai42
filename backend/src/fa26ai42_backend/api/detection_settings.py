"""Per-camera detection settings API endpoints (Dashboard API 4.0.0)."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from fa26ai42_backend.api.dependencies import AdminUser, CurrentUser, DatabaseSession
from fa26ai42_backend.detection_settings import (
    DetectionSettingsPatchRequest,
    get_camera_detection_settings,
    patch_camera_detection_settings,
)

router = APIRouter(prefix="/cameras", tags=["Cấu hình phát hiện"])


@router.get("/{camera_id}/detection-settings")
def read_camera_detection_settings(
    camera_id: UUID,
    request: Request,
    session: DatabaseSession,
    current_user: CurrentUser,
) -> dict[str, Any]:
    del current_user
    redis = getattr(request.app.state, "live_redis", None)
    return get_camera_detection_settings(session, camera_id, redis)


@router.patch("/{camera_id}/detection-settings")
def update_camera_detection_settings(
    camera_id: UUID,
    body: DetectionSettingsPatchRequest,
    request: Request,
    session: DatabaseSession,
    admin: AdminUser,
) -> dict[str, Any]:
    redis = getattr(request.app.state, "live_redis", None)
    return patch_camera_detection_settings(
        session,
        camera_id=camera_id,
        body=body,
        actor=admin,
        redis=redis,
    )

