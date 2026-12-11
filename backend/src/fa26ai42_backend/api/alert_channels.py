from __future__ import annotations

from uuid import UUID, uuid5

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from fa26ai42_backend.alert_config import allowed_secret_ref
from fa26ai42_backend.alert_deliveries import SendResult
from fa26ai42_backend.api.dependencies import AdminUser, DatabaseSession
from fa26ai42_backend.models import AlertChannel, AlertDelivery, BehaviorOccurrence, Event
from fa26ai42_backend.schemas import (
    AlertChannelCreate,
    AlertChannelResponse,
    AlertChannelUpdate,
    AlertDeliveryPage,
    AlertDeliveryResponse,
)


router = APIRouter(prefix="/alert-channels", tags=["Kênh cảnh báo"])


def get_channel_or_404(session: DatabaseSession, public_id: UUID, *, lock: bool = False) -> AlertChannel:
    query = select(AlertChannel).where(AlertChannel.public_id == public_id)
    channel = session.scalar(query.with_for_update() if lock else query)
    if channel is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy kênh cảnh báo")
    return channel


def commit_channel(session: DatabaseSession, channel: AlertChannel) -> AlertChannel:
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Tên kênh cảnh báo đã tồn tại") from None
    session.refresh(channel)
    return channel


def require_secret_ref(channel_type: str, secret_ref: str | None) -> None:
    if not allowed_secret_ref(channel_type, secret_ref):
        raise HTTPException(status_code=422, detail="Tham chiếu bí mật không phù hợp với loại kênh")


def delivery_response(delivery: AlertDelivery, channel_id: UUID, event_id: UUID | None,
                      occurrence_id: UUID | None = None) -> AlertDeliveryResponse:
    code = delivery.last_error_code
    if code is not None and code not in {*SendResult, "attempts_exhausted", "channel_disabled"}:
        code = "delivery_error"
    return AlertDeliveryResponse(
        delivery_ref=uuid5(channel_id, str(delivery.id)),
        event_id=event_id,
        occurrence_id=occurrence_id,
        subject_type="security_event" if event_id is not None else "behavior_occurrence" if occurrence_id is not None else "test",
        status=delivery.status,
        attempt_count=delivery.attempt_count,
        created_at=delivery.created_at,
        next_attempt_at=delivery.next_attempt_at,
        sent_at=delivery.sent_at,
        last_error_code=code,
    )


@router.get("", response_model=list[AlertChannelResponse])
def list_channels(session: DatabaseSession, admin: AdminUser) -> list[AlertChannel]:
    del admin
    return list(session.scalars(select(AlertChannel).order_by(AlertChannel.id).limit(200)))


@router.post("", response_model=AlertChannelResponse, status_code=status.HTTP_201_CREATED)
def create_channel(
    body: AlertChannelCreate,
    session: DatabaseSession,
    admin: AdminUser,
) -> AlertChannel:
    del admin
    require_secret_ref(body.channel_type, body.secret_ref)
    channel = AlertChannel(**body.model_dump())
    session.add(channel)
    return commit_channel(session, channel)


@router.patch("/{public_id}", response_model=AlertChannelResponse)
def update_channel(
    public_id: UUID,
    body: AlertChannelUpdate,
    session: DatabaseSession,
    admin: AdminUser,
) -> AlertChannel:
    del admin
    channel = get_channel_or_404(session, public_id)
    changes = body.model_dump(exclude_unset=True)
    if "secret_ref" in changes:
        require_secret_ref(channel.channel_type, body.secret_ref)
    for field, value in changes.items():
        setattr(channel, field, value)
    return commit_channel(session, channel)


@router.delete("/{public_id}", status_code=status.HTTP_204_NO_CONTENT)
def disable_channel(
    public_id: UUID,
    session: DatabaseSession,
    admin: AdminUser,
) -> Response:
    del admin
    channel = get_channel_or_404(session, public_id)
    channel.enabled = False
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{public_id}/test-send", response_model=AlertDeliveryResponse, status_code=status.HTTP_202_ACCEPTED)
def queue_test_delivery(public_id: UUID, session: DatabaseSession, admin: AdminUser) -> AlertDeliveryResponse:
    del admin
    channel = get_channel_or_404(session, public_id, lock=True)
    if not channel.enabled:
        raise HTTPException(status_code=409, detail="Hãy bật kênh trước khi gửi thử")
    require_secret_ref(channel.channel_type, channel.secret_ref)
    delivery = AlertDelivery(channel_id=channel.id, event_id=None, status="pending")
    session.add(delivery)
    session.commit()
    return delivery_response(delivery, channel.public_id, None)


@router.get("/{public_id}/deliveries", response_model=AlertDeliveryPage)
def list_deliveries(
    public_id: UUID,
    session: DatabaseSession,
    admin: AdminUser,
    limit: int = Query(default=25, ge=1, le=100),
    before: int | None = Query(default=None, ge=1, le=2**63 - 1),
) -> AlertDeliveryPage:
    del admin
    channel = get_channel_or_404(session, public_id)
    query = (
        select(AlertDelivery, Event.event_id, BehaviorOccurrence.occurrence_id)
        .outerjoin(Event, Event.id == AlertDelivery.event_id)
        .outerjoin(BehaviorOccurrence, BehaviorOccurrence.id == AlertDelivery.behavior_occurrence_id)
        .where(AlertDelivery.channel_id == channel.id)
        .order_by(AlertDelivery.id.desc())
        .limit(limit + 1)
    )
    if before is not None:
        query = query.where(AlertDelivery.id < before)
    rows = session.execute(query).all()
    page = rows[:limit]
    return AlertDeliveryPage(
        items=[delivery_response(delivery, channel.public_id, event_id, occurrence_id)
               for delivery, event_id, occurrence_id in page],
        next_cursor=str(page[-1][0].id) if len(rows) > limit else None,
    )
