"""Admin API routes for storage stats, settings, manual deletion, cleanup, and Delete All."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request

from fa26ai42_backend.api.dependencies import AdminUser, CurrentUser, DatabaseSession
from fa26ai42_backend.storage_service import (
    DeleteAllRequest,
    StorageCleanupRequest,
    StorageSettingsPatch,
    delete_subject_media,
    execute_delete_all,
    get_storage_stats,
    get_ui_flags,
    run_storage_cleanup,
    update_storage_settings,
)

router = APIRouter(prefix="/storage", tags=["Kho lưu video"])


@router.get("/ui-flags")
def storage_ui_flags(request: Request, current_user: CurrentUser) -> dict[str, bool]:
    return get_ui_flags(request.app.state.settings.media_root, request.app.state.live_redis, current_user)


@router.get("/stats")
def storage_stats(
    request: Request,
    session: DatabaseSession,
    admin_user: AdminUser,
) -> dict[str, Any]:
    del admin_user
    return get_storage_stats(
        session,
        media_root=request.app.state.settings.media_root,
        redis=request.app.state.live_redis,
        rpc=request.app.state.media_rpc_client,
    )


@router.patch("/settings")
def patch_storage_settings(
    request: Request,
    admin_user: AdminUser,
    body: StorageSettingsPatch,
) -> dict[str, Any]:
    del admin_user
    return update_storage_settings(
        media_root=request.app.state.settings.media_root,
        redis=request.app.state.live_redis,
        rpc=request.app.state.media_rpc_client,
        patch=body,
    )


@router.delete("/media/{subject_type}/{subject_id}")
def delete_media_item(
    request: Request,
    session: DatabaseSession,
    admin_user: AdminUser,
    subject_type: Literal["security_event", "behavior_occurrence"],
    subject_id: UUID,
    include_snapshots: bool = Query(default=False),
) -> dict[str, Any]:
    del admin_user
    return delete_subject_media(
        session,
        rpc=request.app.state.media_rpc_client,
        subject_type=subject_type,
        subject_id=subject_id,
        include_snapshots=include_snapshots,
    )


@router.post("/cleanup")
def cleanup_storage(
    request: Request,
    session: DatabaseSession,
    admin_user: AdminUser,
    body: StorageCleanupRequest,
) -> dict[str, Any]:
    return run_storage_cleanup(
        session,
        media_root=request.app.state.settings.media_root,
        redis=request.app.state.live_redis,
        rpc=request.app.state.media_rpc_client,
        user=admin_user,
        body=body,
    )


@router.post("/delete-all")
def delete_all_history_and_media(
    request: Request,
    session: DatabaseSession,
    admin_user: AdminUser,
    body: DeleteAllRequest,
) -> dict[str, Any]:
    return execute_delete_all(
        session,
        media_root=request.app.state.settings.media_root,
        redis=request.app.state.live_redis,
        rpc=request.app.state.media_rpc_client,
        user=admin_user,
        password=body.password,
    )

