from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from fa26ai42_backend.alert_visibility import event_is_hidden, hidden_event_expression
from fa26ai42_backend.models import Event, EventGroup, User
from tests.integration.test_event_groups import insert, occurrence
from tests.integration.test_event_ingestion import seed_contract_references
from tests.integration.test_individual_alert_compatibility import ingest


def test_visibility_keeps_legacy_tombstone_members_hidden_through_aliases(session_factory):
    seed_contract_references(session_factory)
    base = datetime.now(UTC)-timedelta(hours=1)
    insert(session_factory,occurrence(base=base),occurrence(601,base=base))
    with session_factory.begin() as session:
        events = session.scalars(select(Event).order_by(Event.id)).all()
        assert not event_is_hidden(session,events[0])
        first, second = session.scalars(select(EventGroup).order_by(EventGroup.id)).all()
        first.merged_into_id = second.id
        second.deleted_at = datetime.now(UTC)
        second.deleted_by_user_id = session.scalar(select(User.id))
        session.flush()
        assert all(event_is_hidden(session,event) for event in events)
        assert session.execute(select(Event.id,hidden_event_expression()).order_by(Event.id)).all() == [(events[0].id,True),(events[1].id,True)]
        # Cycles must terminate and fail closed, without relying on long UUID prefixes.
        second.deleted_at = second.deleted_by_user_id = None
        second.merged_into_id = first.id
        session.flush()
        assert all(event_is_hidden(session,event) for event in events)


def test_ungrouped_event_visibility_uses_own_tombstone_only(session_factory):
    seed_contract_references(session_factory)
    ingest(session_factory,occurrence())
    with session_factory.begin() as session:
        event = session.scalar(select(Event))
        assert event.group_id is None and not event_is_hidden(session,event)
        event.deleted_at = datetime.now(UTC)
        event.deleted_by_user_id = session.scalar(select(User.id))
        session.flush()
        assert event_is_hidden(session,event)
