"""Single visibility policy for original events and historical group aliases."""
from sqlalchemy import and_, any_, exists, not_, or_, select
from sqlalchemy.dialects.postgresql import array
from sqlalchemy.orm import aliased

from fa26ai42_backend.models import Event, EventGroup


def hidden_event_expression():
    """SQL expression correlated to Event, safe for alias cycles and missing roots."""
    root = aliased(EventGroup)
    chain = select(root.id.label('origin_id'),root.id.label('group_id'),
                   root.merged_into_id.label('parent_id'),root.deleted_at.label('deleted_at'),
                   array([root.id]).label('path')).cte(recursive=True)
    parent = aliased(EventGroup)
    chain = chain.union_all(select(chain.c.origin_id,parent.id,parent.merged_into_id,parent.deleted_at,
                                   chain.c.path+array([parent.id]))
        .join(parent,parent.id==chain.c.parent_id)
        .where(not_(parent.id==any_(chain.c.path))))
    tombstone = exists(select(1).where(chain.c.origin_id==Event.group_id,chain.c.deleted_at.is_not(None)))
    canonical = exists(select(1).where(chain.c.origin_id==Event.group_id,chain.c.parent_id.is_(None)))
    return or_(Event.deleted_at.is_not(None),and_(Event.group_id.is_not(None),or_(tombstone,not_(canonical))))


def event_is_hidden(session, event: Event) -> bool:
    if event.deleted_at is not None:
        return True
    if event.group_id is None:
        return False
    return bool(session.scalar(select(hidden_event_expression()).where(Event.id==event.id)))
