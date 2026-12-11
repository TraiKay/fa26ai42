from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import Select, select

from fa26ai42_backend.api.dependencies import CurrentUser, DatabaseSession
from fa26ai42_backend.event_realtime import (
    EventUpdateBroker,
    EventUpdatePublishError,
    EventUpdateReadError,
)
from fa26ai42_backend.live_frames import resolve_live_frame_image
from fa26ai42_backend.alert_visibility import event_is_hidden
from fa26ai42_backend.event_groups import refresh_legacy_group, lock_event
from fa26ai42_backend.models import (
    Camera,
    Event,
    EventHandlingTransition,
    EventTransition,
    Roi,
    User,
)
from fa26ai42_backend.schemas import (
    EventHandlingTransitionResponse,
    EventHandlingUpdate,
    EventResponse,
    EventTransitionResponse,
)


router = APIRouter(prefix="/events", tags=["Sự kiện"])


def event_response(
    event: Event,
    camera_id: UUID,
    roi_id: UUID,
    handled_by_user_public_id: UUID | None,
    hidden: bool | None = None,
) -> EventResponse:
    return EventResponse(
        event_id=event.event_id,
        revision=event.revision,
        hidden=bool(event.deleted_at) if hidden is None else hidden,
        schema_version=event.schema_version,
        camera_id=camera_id,
        roi_id=roi_id,
        canonical_track_id=event.canonical_track_id,
        event_type=event.event_type,
        status=event.status,
        handling_status=event.handling_status,
        handled_by_user_public_id=handled_by_user_public_id,
        handled_at=event.handled_at,
        handling_note=event.handling_note,
        object_class=event.object_class,
        object_group=event.object_group,
        confidence=float(event.confidence),
        bbox=event.bbox,
        foot_point=event.foot_point,
        risk_score=event.risk_score,
        risk_level=event.risk_level,
        dedup_key=event.dedup_key,
        started_at=event.started_at,
        last_observed_at=event.last_observed_at,
        ended_at=event.ended_at,
        snapshot_path=event.snapshot_path,
        clip_path=event.clip_path,
        metadata=event.event_metadata,
    )


def base_event_query() -> Select[tuple[Event, UUID, UUID, UUID | None]]:
    return (
        select(Event, Camera.public_id, Roi.public_id, User.public_id)
        .join(Camera, Camera.id == Event.camera_id)
        .join(Roi, Roi.id == Event.roi_id)
        .outerjoin(User, User.id == Event.handled_by_user_id)
    )


def load_event_response(session: DatabaseSession, event_id: UUID) -> EventResponse | None:
    row = session.execute(base_event_query().where(Event.event_id == event_id)).one_or_none()
    return event_response(*row, hidden=event_is_hidden(session, row[0])) if row is not None else None


@router.get("/stream")
def stream_events(
    request: Request,
    current_user: CurrentUser,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    del current_user
    broker: EventUpdateBroker = request.app.state.event_update_broker
    session_factory = request.app.state.session_factory

    def generate():  # type: ignore[no-untyped-def]
        try:
            reader = getattr(broker, "iter_subjects", None)
            references = reader(last_event_id) if reader is not None else (
                (cursor, "security_event", identifier) for cursor, identifier in broker.iter_event_ids(last_event_id)
            )
            for cursor, subject_type, identifier in references:
                if cursor is None or identifier is None:
                    yield ": heartbeat\n\n"
                    continue
                with session_factory() as session:
                    if subject_type == "security_event":
                        payload = load_event_response(session, identifier)
                        event_name = "security-event"
                    elif subject_type == "behavior_occurrence":
                        from fa26ai42_backend.api.behaviors import load_behavior_response
                        payload = load_behavior_response(session, identifier)
                        event_name = "behavior-occurrence"
                    else:
                        continue
                if payload is None:
                    continue
                yield (
                    f"id: {cursor}\n"
                    f"event: {event_name}\n"
                    f"data: {payload.model_dump_json()}\n\n"
                )
        except EventUpdateReadError:
            yield "event: service-error\ndata: {}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("", response_model=list[EventResponse])
def list_events(
    session: DatabaseSession,
    current_user: CurrentUser,
    event_status: str | None = Query(default=None, alias="status", pattern="^(active|ended)$"),
    event_type: str | None = Query(default=None, pattern="^(intrusion|restricted|loitering)$"),
    risk_level: str | None = Query(default=None, pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$"),
    camera_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=200),
) -> list[EventResponse]:
    del current_user
    query = base_event_query()
    if event_status:
        query = query.where(Event.status == event_status)
    if event_type:
        query = query.where(Event.event_type == event_type)
    if risk_level:
        query = query.where(Event.risk_level == risk_level)
    if camera_id:
        query = query.where(Camera.public_id == camera_id)
    rows = session.execute(query.order_by(Event.started_at.desc(), Event.id.desc()).limit(limit))
    return [event_response(event, camera, roi, handler, hidden=event_is_hidden(session, event))
            for event, camera, roi, handler in rows]


@router.get("/{event_id}", response_model=EventResponse)
def read_event(
    event_id: UUID,
    session: DatabaseSession,
    current_user: CurrentUser,
) -> EventResponse:
    del current_user
    response = load_event_response(session, event_id)
    if response is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện")
    return response


@router.get(
    "/{event_id}/snapshot",
    response_class=FileResponse,
    responses={
        200: {"content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}}},
        401: {"description": "Cần xác thực"},
        404: {"description": "Không tìm thấy ảnh bằng chứng"},
    },
)
def read_event_snapshot(
    event_id: UUID,
    request: Request,
    session: DatabaseSession,
    current_user: CurrentUser,
) -> FileResponse:
    del current_user
    snapshot_path = session.scalar(select(Event.snapshot_path).where(Event.event_id == event_id))
    if snapshot_path is not None:
        try:
            path = resolve_live_frame_image(request.app.state.settings.media_root, snapshot_path)
            if path.is_file():
                return FileResponse(
                    path, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"}
                )
        except (OSError, RuntimeError, ValueError):
            # Reject unsafe or unresolvable paths without exposing storage details.
            pass
    raise HTTPException(status_code=404, detail="Không tìm thấy ảnh bằng chứng")


@router.patch("/{event_id}/handling", response_model=EventResponse)
def update_event_handling(
    event_id: UUID,
    body: EventHandlingUpdate,
    request: Request,
    session: DatabaseSession,
    current_user: CurrentUser,
) -> EventResponse:
    reference = session.scalar(select(Event).where(Event.event_id == event_id))
    if reference is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện")
    lock_event(session, reference)
    event = session.execute(
        select(Event).where(Event.event_id == event_id).with_for_update().execution_options(populate_existing=True)
    ).scalar_one()
    allowed = {
        "new": {"acknowledged", "resolved", "dismissed", "false_alarm"},
        "acknowledged": {"resolved", "dismissed", "false_alarm"},
        "resolved": set(),
        "dismissed": set(),
        "false_alarm": set(),
    }
    requested_status = body.handling_status
    if requested_status != event.handling_status:
        if requested_status not in allowed[event.handling_status]:
            raise HTTPException(
                status_code=409, detail="Chuyển trạng thái xử lý không hợp lệ"
            )
        occurred_at = datetime.now(UTC)
        session.add(
            EventHandlingTransition(
                event_id=event.id,
                from_status=event.handling_status,
                to_status=requested_status,
                handled_by_user_id=current_user.id,
                note=body.note,
                occurred_at=occurred_at,
            )
        )
        event.handling_status = requested_status
        event.handled_by_user_id = current_user.id
        event.handled_at = occurred_at
        event.handling_note = body.note
        event.revision += 1
        refresh_legacy_group(session, event, force_revision=True)
        session.commit()
    broker: EventUpdateBroker = request.app.state.event_update_broker
    try:
        broker.publish(event_id)
    except EventUpdatePublishError:
        raise HTTPException(
            status_code=503, detail="Không thể phát cập nhật sự kiện"
        ) from None
    response = load_event_response(session, event_id)
    if response is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện")
    return response


@router.get(
    "/{event_id}/handling-transitions",
    response_model=list[EventHandlingTransitionResponse],
)
def list_event_handling_transitions(
    event_id: UUID,
    session: DatabaseSession,
    current_user: CurrentUser,
) -> list[EventHandlingTransitionResponse]:
    del current_user
    internal_id = session.scalar(select(Event.id).where(Event.event_id == event_id))
    if internal_id is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện")
    rows = session.execute(
        select(EventHandlingTransition, User.public_id)
        .join(User, User.id == EventHandlingTransition.handled_by_user_id)
        .where(EventHandlingTransition.event_id == internal_id)
        .order_by(EventHandlingTransition.occurred_at, EventHandlingTransition.id)
    )
    return [
        EventHandlingTransitionResponse(
            from_status=transition.from_status,
            to_status=transition.to_status,
            handled_by_user_public_id=user_id,
            note=transition.note,
            occurred_at=transition.occurred_at,
        )
        for transition, user_id in rows
    ]


@router.get("/{event_id}/transitions", response_model=list[EventTransitionResponse])
def list_event_transitions(
    event_id: UUID,
    session: DatabaseSession,
    current_user: CurrentUser,
) -> list[EventTransition]:
    del current_user
    internal_id = session.scalar(select(Event.id).where(Event.event_id == event_id))
    if internal_id is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện")
    return list(
        session.scalars(
            select(EventTransition)
            .where(EventTransition.event_id == internal_id)
            .order_by(EventTransition.occurred_at, EventTransition.id)
        )
    )
