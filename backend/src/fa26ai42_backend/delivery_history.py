"""Read-only, subject-scoped delivery pages sharing stable references and errors."""
from datetime import datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from fa26ai42_backend.api.alert_channels import delivery_response
from fa26ai42_backend.api.event_groups import cursor_decode, cursor_encode
from fa26ai42_backend.models import AlertChannel, AlertDelivery, BehaviorOccurrence, Event
from fa26ai42_backend.schemas import AlertDeliveryResponse, ApiModel


class SubjectDeliveryResponse(AlertDeliveryResponse):
    channel_type: str
    channel_name: str


class SubjectDeliveryPage(ApiModel):
    items: list[SubjectDeliveryResponse]
    next_cursor: str | None


def list_subject_deliveries(request, session, *, event_id: UUID | None = None,
                            occurrence_id: UUID | None = None, limit: int = 50,
                            cursor: str | None = None) -> SubjectDeliveryPage:
    if (event_id is None) == (occurrence_id is None):
        raise ValueError("Exactly one delivery subject is required")
    if event_id is not None:
        key = session.scalar(select(Event.id).where(Event.event_id == event_id))
        condition = AlertDelivery.event_id == key
        scope = "event-deliveries:" + str(event_id)
    else:
        key = session.scalar(select(BehaviorOccurrence.id).where(BehaviorOccurrence.occurrence_id == occurrence_id))
        condition = AlertDelivery.behavior_occurrence_id == key
        scope = "behavior-deliveries:" + str(occurrence_id)
    if key is None:
        raise HTTPException(404, "Không tìm thấy sự kiện hoặc lượt hành vi")
    rows = session.execute(select(AlertDelivery, AlertChannel).join(AlertChannel).where(condition)).all()
    items = [SubjectDeliveryResponse(
        **delivery_response(delivery, channel.public_id, event_id, occurrence_id).model_dump(),
        channel_type=channel.channel_type, channel_name=channel.name,
    ) for delivery, channel in rows]
    items.sort(key=lambda row: (row.created_at, row.delivery_ref.int), reverse=True)
    if cursor:
        after = cursor_decode(request, cursor, scope)
        try:
            if not isinstance(after, list) or len(after) != 2:
                raise ValueError("Invalid cursor key")
            at, reference = datetime.fromisoformat(after[0]), UUID(after[1])
            if at.utcoffset() is None:
                raise ValueError("Cursor time requires timezone")
        except (TypeError, ValueError, AttributeError):
            raise HTTPException(409, "Cursor không hợp lệ, hãy tải lại lịch sử gửi") from None
        items = [row for row in items if (row.created_at, row.delivery_ref.int) < (at, reference.int)]
    next_cursor = None
    if len(items) > limit:
        last = items[limit - 1]
        next_cursor = cursor_encode(request, {"scope": scope, "after": [last.created_at.isoformat(), str(last.delivery_ref)]})
    return SubjectDeliveryPage(items=items[:limit], next_cursor=next_cursor)
