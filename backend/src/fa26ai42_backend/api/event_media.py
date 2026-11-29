from __future__ import annotations

from pathlib import PurePosixPath
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import select

from fa26ai42_backend.api.dependencies import CurrentUser, DatabaseSession
from fa26ai42_backend.live_frames import resolve_live_frame_image
from fa26ai42_backend.models import Event, EventEvidence
from fa26ai42_backend.delivery_history import SubjectDeliveryPage, SubjectDeliveryResponse, list_subject_deliveries

router = APIRouter(prefix="/events", tags=["Bằng chứng và gửi cảnh báo"])


# Keep the former import names for existing clients/tests.
EventDeliveryResponse = SubjectDeliveryResponse
EventDeliveryPage = SubjectDeliveryPage


@router.get("/{event_id}/full-snapshot", response_class=FileResponse,
            responses={200: {"content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}}}})
def full_snapshot(event_id: UUID, request: Request, session: DatabaseSession, current_user: CurrentUser):
    capture = session.scalar(select(EventEvidence).join(Event, Event.id == EventEvidence.event_id)
                             .where(Event.event_id == event_id))
    if capture is not None and capture.full_snapshot_path is not None:
        try:
            target = resolve_live_frame_image(request.app.state.settings.media_root, capture.full_snapshot_path)
            if target.is_file():
                return FileResponse(target, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})
        except (OSError, RuntimeError, ValueError):
            pass
    raise HTTPException(404, "Không tìm thấy ảnh toàn khung")


@router.get("/{event_id}/clip", response_class=FileResponse,
            responses={200: {"content": {"video/mp4": {"schema": {"type": "string", "format": "binary"}}}},
                       206: {"description": "Một phần clip theo Range"}, 416: {"description": "Range không hợp lệ"}})
def event_clip(event_id: UUID, request: Request, session: DatabaseSession, current_user: CurrentUser):
    clip_path = session.scalar(select(Event.clip_path).where(Event.event_id == event_id))
    if clip_path is not None:
        try:
            relative = PurePosixPath(clip_path)
            if (relative.is_absolute() or relative.suffix.lower() != ".mp4"
                    or relative.name.lower().endswith(".part.mp4") or ".." in relative.parts
                    or "\\" in clip_path or ":" in clip_path or clip_path.startswith("~")):
                raise ValueError("Unsafe clip path")
            root = request.app.state.settings.media_root.resolve()
            target = root.joinpath(*relative.parts).resolve()
            if target.is_relative_to(root) and target.is_file():
                return FileResponse(target, media_type="video/mp4", headers={"Cache-Control": "private, no-store"})
        except (OSError, RuntimeError, ValueError):
            pass
    raise HTTPException(404, "Clip chưa sẵn sàng hoặc không tồn tại")


@router.get("/{event_id}/deliveries", response_model=EventDeliveryPage)
def event_deliveries(event_id: UUID, request: Request, session: DatabaseSession, current_user: CurrentUser,
                     limit: int = Query(default=50, ge=1, le=200),
                     cursor: str | None = Query(default=None, max_length=4096)):
    return list_subject_deliveries(request, session, event_id=event_id, limit=limit, cursor=cursor)
