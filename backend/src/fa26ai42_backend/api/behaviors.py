from datetime import UTC, datetime
import logging
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import select, tuple_

from fa26ai42_backend.api.dependencies import CurrentUser, DatabaseSession
from fa26ai42_backend.api.event_groups import cursor_decode, cursor_encode
from fa26ai42_backend.behavior_contract import BehaviorKind, RiskLevel
from fa26ai42_backend.event_realtime import EventUpdatePublishError
from fa26ai42_backend.models import BehaviorHandlingTransition, BehaviorOccurrence, Camera, Roi
from fa26ai42_backend.schemas import ApiModel, EventHandlingUpdate, HandlingStatus
from fa26ai42_backend.storage_service import request_roi_clip

router = APIRouter(prefix="/behavior-occurrences", tags=["Hành vi"])
logger = logging.getLogger(__name__)


class BehaviorItem(ApiModel):
    occurrence_id: UUID
    camera_id: UUID
    camera_name: str
    roi_id: UUID | None
    roi_name: str | None
    camera_session_id: UUID
    kind: BehaviorKind
    status: Literal["active", "ended"]
    present_since: datetime
    started_at: datetime
    last_observed_at: datetime
    ended_at: datetime | None
    observed_duration_ms: int
    risk_level: RiskLevel
    handling_status: HandlingStatus
    handled_at: datetime | None
    person_track_ids: list[str]
    vehicle_track_id: str | None
    group_id: UUID | None
    end_reason: str | None
    has_snapshot: bool
    has_clip: bool


class BehaviorPage(ApiModel):
    items: list[BehaviorItem]
    next_cursor: str | None


def query():
    return (select(BehaviorOccurrence, Camera, Roi).join(Camera, Camera.id == BehaviorOccurrence.camera_id)
            .outerjoin(Roi, Roi.id == BehaviorOccurrence.roi_id))


def item(event: BehaviorOccurrence, camera: Camera, roi: Roi | None) -> BehaviorItem:
    return BehaviorItem(
        occurrence_id=event.occurrence_id, camera_id=camera.public_id, camera_name=camera.name,
        roi_id=roi.public_id if roi else None, roi_name=roi.name if roi else None,
        camera_session_id=event.camera_session_id, kind=event.kind, status=event.status,
        present_since=event.present_since, started_at=event.started_at, last_observed_at=event.last_observed_at,
        ended_at=event.ended_at, observed_duration_ms=event.observed_duration_ms, risk_level=event.risk_level,
        handling_status=event.handling_status, handled_at=event.handled_at,
        has_snapshot=bool(event.snapshot_path), has_clip=bool(event.clip_path), **event.details,
    )


def lookup(session: DatabaseSession, occurrence_id: UUID, *, lock: bool = False):
    statement = query().where(BehaviorOccurrence.occurrence_id == occurrence_id)
    row = session.execute(statement.with_for_update(of=BehaviorOccurrence) if lock else statement).one_or_none()
    if row is None:
        raise HTTPException(404, "Không tìm thấy lượt hành vi")
    return row


def load_behavior_response(session: DatabaseSession, occurrence_id: UUID) -> BehaviorItem | None:
    row = session.execute(query().where(BehaviorOccurrence.occurrence_id == occurrence_id)).one_or_none()
    return item(*row) if row is not None else None


@router.get("", response_model=BehaviorPage)
def list_behaviors(request: Request, session: DatabaseSession, current_user: CurrentUser,
                   camera_id: UUID | None = None, kind: BehaviorKind | None = None,
                   from_time: datetime | None = None, to_time: datetime | None = None,
                   cursor: str | None = Query(default=None, max_length=4096), limit: int = Query(50, ge=1, le=100)):
    del current_user
    if any(value is not None and value.utcoffset() is None for value in (from_time, to_time)) or (
        from_time is not None and to_time is not None and from_time >= to_time
    ):
        raise HTTPException(422, "Khoảng lọc thời gian không hợp lệ")
    statement = query()
    for value, condition in ((camera_id, lambda v: Camera.public_id == v), (kind, lambda v: BehaviorOccurrence.kind == v),
                             (from_time, lambda v: BehaviorOccurrence.started_at >= v),
                             (to_time, lambda v: BehaviorOccurrence.started_at < v)):
        if value is not None:
            statement = statement.where(condition(value))
    scope = f"behaviors:{camera_id}:{kind}:{from_time}:{to_time}"
    if cursor:
        at, identifier = cursor_decode(request, cursor, scope)
        statement = statement.where(tuple_(BehaviorOccurrence.started_at, BehaviorOccurrence.occurrence_id)
                                    < (datetime.fromisoformat(at), UUID(identifier)))
    rows = session.execute(statement.order_by(BehaviorOccurrence.started_at.desc(), BehaviorOccurrence.occurrence_id.desc())
                           .limit(limit + 1)).all()
    items = [item(*row) for row in rows[:limit]]
    next_cursor = None
    if len(rows) > limit:
        last = items[-1]
        next_cursor = cursor_encode(request, {"scope": scope, "after": [last.started_at.isoformat(), str(last.occurrence_id)]})
    return BehaviorPage(items=items, next_cursor=next_cursor)


@router.get("/{occurrence_id}", response_model=BehaviorItem)
def get_behavior(occurrence_id: UUID, session: DatabaseSession, current_user: CurrentUser):
    return item(*lookup(session, occurrence_id))


@router.patch("/{occurrence_id}/handling", response_model=BehaviorItem)
def handle_behavior(occurrence_id: UUID, change: EventHandlingUpdate, request: Request,
                    session: DatabaseSession, current_user: CurrentUser):
    event, camera, roi = lookup(session, occurrence_id, lock=True)
    old = event.handling_status
    if old != change.handling_status:
        if old not in ("new", "acknowledged"):
            raise HTTPException(409, "Lượt đã ở trạng thái kết thúc xử lý")
        event.handling_status = change.handling_status
        event.handled_by_user_id = current_user.id
        event.handled_at = datetime.now(UTC)
        session.add(BehaviorHandlingTransition(occurrence_id=event.id, actor_user_id=current_user.id,
                                              from_status=old, to_status=change.handling_status, note=change.note))
        session.commit()
    publish = getattr(request.app.state.event_update_broker, "publish_behavior", None)
    if publish is not None:
        try:
            publish(occurrence_id)
        except EventUpdatePublishError:
            # Commit remains authoritative. REST reconciliation recovers a missed signal.
            logger.warning("Behavior handling committed without dashboard publication")
    return item(event, camera, roi)


@router.get("/{occurrence_id}/media/{kind}")
def behavior_media(occurrence_id: UUID, kind: Literal["snapshot", "clip"], request: Request,
                   session: DatabaseSession, current_user: CurrentUser,
                   annotated: Literal["none", "roi"] = Query(default="none")):
    del current_user
    event, _, roi = lookup(session, occurrence_id)
    path = event.snapshot_path if kind == "snapshot" else event.clip_path
    suffix = "snapshot.jpg" if kind == "snapshot" else "clip.mp4"
    root = request.app.state.settings.media_root.resolve()
    safe = (root / f"behaviors/{occurrence_id}/{suffix}").resolve()
    if kind == "clip" and annotated == "roi":
        if path != f"behaviors/{occurrence_id}/{suffix}":
            raise HTTPException(404, "Bằng chứng chưa sẵn sàng")
        target = request_roi_clip(
            session,
            media_root=root,
            rpc=request.app.state.media_rpc_client,
            subject_type="behavior_occurrence",
            subject_id=occurrence_id,
            camera_db_id=event.camera_id,
            source_clip_path=path,
            highlight_roi_id=roi.public_id if roi is not None else None,
        )
        return FileResponse(target, media_type="video/mp4", headers={"Cache-Control": "private, no-store"})
    if path != f"behaviors/{occurrence_id}/{suffix}" or not safe.is_relative_to(root) or not safe.is_file():
        raise HTTPException(404, "Bằng chứng chưa sẵn sàng")
    return FileResponse(safe, media_type="image/jpeg" if kind == "snapshot" else "video/mp4",
                        headers={"Cache-Control": "no-store"})
