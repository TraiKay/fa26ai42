"""Compatibility for stored group tombstones and handling receipts after API3."""
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from fa26ai42_backend.models import Event, EventGroup, EventHandlingTransition
from tests.integration.legacy_alert_fixtures import stored_group_operation, stored_group_tombstone
from tests.integration.test_dashboard_api import create_operator, login
from tests.integration.test_event_groups import insert, occurrence, setup


def legacy_closed_group(client, factory, *, count=3):
    headers = setup(client, factory)
    payloads = [occurrence(index, base=datetime.now(UTC)-timedelta(seconds=60)) for index in range(count)]
    insert(factory, *payloads)
    group = client.get('/api/v1/events/groups', headers=headers).json()['items'][0]
    body = stored_group_operation(factory, group['group_id'])
    return headers, group, payloads, body


def test_stored_group_receipt_replays_without_changing_members_or_audit(client, session_factory):
    headers, group, payloads, body = legacy_closed_group(client, session_factory)
    url = f"/api/v1/events/groups/{group['group_id']}"
    stored_group_tombstone(session_factory, group['group_id'])
    with session_factory() as session:
        before = [dict(row) for row in session.execute(select(Event.__table__).order_by(Event.id)).mappings()]
        audits = session.scalar(select(func.count()).select_from(EventHandlingTransition))
    for _ in range(2):
        response = client.patch(url, headers=headers, json=body)
        assert response.status_code == 200 and response.json()['replayed'] is True
        assert response.json()['updated_event_count'] == 3
        assert 'updated_event_ids' not in response.json()
    with session_factory() as session:
        assert before == [dict(row) for row in session.execute(select(Event.__table__).order_by(Event.id)).mappings()]
        assert audits == session.scalar(select(func.count()).select_from(EventHandlingTransition))
    assert client.patch(url, headers=headers, json={**body, 'note':'Khác'}).status_code == 409
    create_operator(session_factory)
    assert client.patch(url, headers=login(client,'operator'), json=body).status_code == 403
    assert client.patch(url, headers=headers, json={**body, 'operation_id':str(uuid4())}).status_code == 410


def test_legacy_tombstone_is_hidden_but_original_events_audit_remain_readable(client, session_factory):
    headers, group, payloads, body = legacy_closed_group(client, session_factory)
    stored_group_tombstone(session_factory, group['group_id'])
    for chip in ('pending','high','today','closed','all'):
        assert client.get('/api/v1/events/groups', headers=headers, params={'chip':chip}).json()['items'] == []
    counts = client.get('/api/v1/events/counts',headers=headers).json()
    assert all(counts[key] == {'group_count':0,'event_count':0} for key in ('pending','high','today','closed','ongoing'))
    url = f"/api/v1/events/groups/{group['group_id']}"
    assert client.get(url,headers=headers).status_code == 404
    assert client.get(url+'/events',headers=headers).status_code == 404
    for payload in payloads:
        event_url = f"/api/v1/events/{payload['event_id']}"
        assert client.get(event_url,headers=headers).json()['handling_status'] == 'resolved'
        assert len(client.get(event_url+'/handling-transitions',headers=headers).json()) == 1
    assert client.delete(url,headers=headers).status_code == 410


def test_retired_group_mutations_still_enforce_auth_and_admin_delete(client,session_factory):
    headers, group, _, body = legacy_closed_group(client,session_factory)
    url = f"/api/v1/events/groups/{group['group_id']}"
    assert client.delete(url).status_code == 401
    assert client.patch(url,json=body).status_code == 401
    create_operator(session_factory)
    assert client.delete(url,headers=login(client,'operator')).status_code == 403
    assert client.delete(url,headers=headers).json()['detail']['code'] == 'group_mutation_retired'
    assert client.delete('/api/v1/events/groups/not-uuid',headers=headers).status_code == 422


def test_legacy_group_alias_to_tombstone_remains_unavailable(client,session_factory):
    headers = setup(client,session_factory)
    base = datetime.now(UTC)-timedelta(hours=1)
    insert(session_factory,occurrence(base=base),occurrence(601,base=base))
    groups = client.get('/api/v1/events/groups',headers=headers).json()['items']
    insert(session_factory,occurrence(300,base=base))
    canonical = client.get('/api/v1/events/groups',headers=headers).json()['items'][0]
    stored_group_operation(session_factory,canonical['group_id'])
    stored_group_tombstone(session_factory,canonical['group_id'])
    for group in groups:
        assert client.get(f"/api/v1/events/groups/{group['group_id']}",headers=headers).status_code == 404


def test_old_group_tombstone_constraint_and_downgrade_guard_remain(session_factory):
    import runpy
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy.exc import DBAPIError, IntegrityError
    from tests.integration.test_event_ingestion import seed_contract_references
    seed_contract_references(session_factory)
    insert(session_factory,occurrence())
    migration = runpy.run_path(str(Path(__file__).resolve().parents[2]/'migrations/versions/d14e20261126_group_soft_delete_v1_4.py'))
    with session_factory.begin() as session:
        group = session.scalar(select(EventGroup))
        with pytest.raises(IntegrityError):
            with session.begin_nested():
                group.deleted_at = datetime.now(UTC)
                session.flush()
    with session_factory() as session:
        group_id = str(session.scalar(select(EventGroup)).public_id)
    stored_group_operation(session_factory,group_id)
    stored_group_tombstone(session_factory,group_id)
    with session_factory.begin() as session:
        with pytest.raises(DBAPIError,match='Cannot downgrade'):
            with session.begin_nested():
                with Operations.context(MigrationContext.configure(session.connection())):
                    migration['downgrade']()
