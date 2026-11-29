from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select

from fa26ai42_backend.event_ingestion import EventIngestionService, default_event_schema_path
from fa26ai42_backend.models import Event, EventGroup, EventHandlingTransition
from tests.integration.test_dashboard_api import FakeEventUpdateBroker, login
from tests.integration.test_event_ingestion import seed_contract_references
from tests.integration.test_event_groups import occurrence


def ingest(factory, *payloads):
    with factory.begin() as session:
        service = EventIngestionService(default_event_schema_path())
        for payload in payloads:
            service.ingest(session, payload)


def test_new_events_are_independent_and_handling_never_creates_group(client, session_factory):
    seed_contract_references(session_factory)
    client.app.state.event_update_broker = FakeEventUpdateBroker()
    headers = login(client, 'admin')
    first = occurrence(base=datetime.now(UTC) - timedelta(seconds=10))
    second = occurrence(2, base=datetime.fromisoformat(first['timestamps']['started_at']))
    ingest(session_factory, first, second, first)
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Event)) == 2
        assert session.scalar(select(func.count()).select_from(EventGroup)) == 0
        assert list(session.scalars(select(Event.group_id))) == [None, None]
    response = client.patch(f"/api/v1/events/{first['event_id']}/handling", headers=headers,
                            json={'handling_status': 'false_alarm'})
    assert response.status_code == 200
    with session_factory() as session:
        events = {str(event.event_id): event for event in session.scalars(select(Event))}
        assert events[first['event_id']].handling_status == 'false_alarm'
        assert events[second['event_id']].handling_status == 'new'
        assert events[first['event_id']].revision == 2
        assert session.scalar(select(func.count()).select_from(EventGroup)) == 0
        assert session.scalar(select(func.count()).select_from(EventHandlingTransition)) == 1
    assert client.patch(f"/api/v1/events/{first['event_id']}/handling", headers=headers,
                        json={'handling_status': 'false_alarm'}).status_code == 200
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(EventHandlingTransition)) == 1


def test_heartbeat_keeps_revision_and_end_changes_it(session_factory):
    seed_contract_references(session_factory)
    data = occurrence()
    ingest(session_factory, data)
    heartbeat = deepcopy(data)
    heartbeat['lifecycle'] = 'update'
    heartbeat['timestamps']['last_observed_at'] = (datetime.fromisoformat(data['timestamps']['started_at']) + timedelta(seconds=1)).isoformat()
    ingest(session_factory, heartbeat)
    with session_factory() as session:
        assert session.scalar(select(Event)).revision == 1
    end = deepcopy(heartbeat)
    end['lifecycle'] = 'end'
    end['timestamps']['ended_at'] = heartbeat['timestamps']['last_observed_at']
    ingest(session_factory, end, end)
    with session_factory() as session:
        event = session.scalar(select(Event))
        assert event.revision == 2 and event.status == 'ended' and event.group_id is None


def test_group_mutations_are_gone_without_changing_individual_events(client, session_factory):
    seed_contract_references(session_factory)
    headers = login(client, 'admin')
    data = occurrence()
    ingest(session_factory, data)
    group_id = uuid4()
    body = {'operation_id': str(uuid4()), 'expected_revision': 1,
            'expected_pending_count': 1, 'handling_status': 'resolved'}
    for response in (client.patch(f'/api/v1/events/groups/{group_id}', headers=headers, json=body),
                     client.delete(f'/api/v1/events/groups/{group_id}', headers=headers)):
        assert response.status_code == 410
        assert response.json()['detail']['code'] == 'group_mutation_retired'
    with session_factory() as session:
        assert session.scalar(select(Event)).handling_status == 'new'
        assert session.scalar(select(func.count()).select_from(EventHandlingTransition)) == 0


def test_legacy_backfill_cannot_regroup_new_independent_alerts(session_factory):
    import pytest
    from fa26ai42_backend.event_groups import backfill_groups
    seed_contract_references(session_factory)
    ingest(session_factory, occurrence())
    with session_factory.begin() as session:
        assert backfill_groups(session)['ungrouped_event_count'] == 1
        with pytest.raises(ValueError, match='retired'):
            backfill_groups(session, dry_run=False)
        assert session.scalar(select(func.count()).select_from(EventGroup)) == 0
