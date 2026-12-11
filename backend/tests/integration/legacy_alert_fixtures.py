"""Explicit stored v2 fixtures, never calls retired group mutation endpoints."""
import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select

from fa26ai42_backend.event_groups import refresh_group
from fa26ai42_backend.models import Event, EventGroup, EventGroupHandlingOperation, EventHandlingTransition, User


def stored_group_operation(factory, group_id, *, status='resolved', note='Kiểm tra trước nâng cấp'):
    body = {'operation_id': str(uuid4()), 'expected_revision': 1,
            'expected_pending_count': 1, 'handling_status': status, 'note': note}
    with factory.begin() as session:
        group = session.scalar(select(EventGroup).where(EventGroup.public_id == UUID(group_id)))
        actor = session.scalar(select(User).where(User.username == 'admin'))
        members = session.scalars(select(Event).where(Event.group_id == group.id)).all()
        body.update(expected_revision=group.revision, expected_pending_count=len(members))
        checksum = hashlib.sha256(json.dumps({'group_id': group_id, **body}, sort_keys=True,
                                            separators=(',', ':')).encode()).hexdigest()
        at = datetime.now(UTC)
        operation = EventGroupHandlingOperation(operation_id=UUID(body['operation_id']),
            requested_group_id=group.id, actor_user_id=actor.id, expected_revision=group.revision,
            request_checksum=checksum, target_status=status, note=note, result={})
        session.add(operation)
        session.flush()
        for event in members:
            session.add(EventHandlingTransition(event_id=event.id, from_status=event.handling_status,
                to_status=status, handled_by_user_id=actor.id, note=note, occurred_at=at,
                batch_operation_id=operation.operation_id))
            event.handling_status = status
            event.handled_by_user_id = actor.id
            event.handled_at = at
            event.handling_note = note
        refresh_group(session, group, force_revision=True)
        operation.result = {'operation_id': body['operation_id'], 'group_id': group_id,
            'revision': group.revision, 'updated_event_count': len(members), 'remaining_pending_count': 0,
            'handling_status': status, 'handled_at': at.isoformat(), 'replayed': False,
            'stream_sync': 'published', 'updated_event_ids': [str(event.event_id) for event in members],
            'previous_revision': body['expected_revision']}
    return body


def stored_group_tombstone(factory, group_id):
    with factory.begin() as session:
        group = session.scalar(select(EventGroup).where(EventGroup.public_id == UUID(group_id)))
        actor = session.scalar(select(User).where(User.username == 'admin'))
        group.deleted_at = datetime.now(UTC)
        group.deleted_by_user_id = actor.id
        group.revision += 1
