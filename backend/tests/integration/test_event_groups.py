from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from concurrent.futures import ThreadPoolExecutor

import pytest

from sqlalchemy import func, select

from fa26ai42_backend.event_groups import attach_event
from fa26ai42_backend.event_ingestion import EventIngestionService, default_event_schema_path
from fa26ai42_backend.models import Event, EventHandlingTransition
from tests.integration.test_dashboard_api import (
    FakeEventUpdateBroker, FailingEventUpdateBroker, create_operator, login,
)
from tests.integration.test_event_ingestion import read_example, seed_contract_references


def occurrence(offset=0, *, base=None, level="HIGH", event_type="intrusion"):
    data = deepcopy(read_example("event-start-v1.json"))
    data["event_id"] = str(uuid4())
    data["canonical_track_id"] = f"session:{uuid4().int}"
    data["event_type"] = event_type
    data["dedup_key"] = ":".join(str(data[key]) for key in (
        "camera_id", "roi_id", "event_type", "canonical_track_id"
    ))
    at = (base or datetime.now(UTC)) + timedelta(seconds=offset)
    data["timestamps"] = {
        "started_at": at.isoformat(), "last_observed_at": at.isoformat(), "ended_at": None,
    }
    data["risk"] = {"score": {"LOW": 20, "MEDIUM": 40, "HIGH": 70, "CRITICAL": 90}[level],
                    "level": level, "factors": {"base": 70, "duration_bonus": 0}}
    return data


def insert(factory, *payloads):
    """Seed historical v2 group fixtures explicitly, outside current ingestion."""
    service = EventIngestionService(default_event_schema_path())
    with factory.begin() as session:
        for payload in payloads:
            service.ingest(session, payload)
            event = session.scalar(select(Event).where(Event.event_id == UUID(payload["event_id"])))
            if event.group_id is None:
                attach_event(session, event)


def setup(client, factory):
    seed_contract_references(factory)
    client.app.state.event_update_broker = FakeEventUpdateBroker()
    return login(client, "admin")


def test_hundred_occurrences_group_and_updates_do_not_inflate_counts(client, session_factory):
    headers = setup(client, session_factory)
    base = datetime.now(UTC) - timedelta(seconds=300)
    items = [occurrence(index, base=base) for index in range(100)]
    insert(session_factory, *items)
    update = deepcopy(items[-1])
    update["lifecycle"] = "update"
    update["timestamps"]["last_observed_at"] = datetime.now(UTC).isoformat()
    insert(session_factory, update, update)
    response = client.get('/api/v1/events/groups', headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body['items']) == 1
    group = body['items'][0]
    assert group['event_count'] == group['pending_count'] == 100
    assert group['camera_name'] == group['roi_name'] == 'Cổng sau'
    counts = client.get('/api/v1/events/counts', headers=headers).json()
    assert counts['pending'] == {'group_count': 1, 'event_count': 100}
    assert counts['ongoing']['event_count'] == 1
    page = client.get(f"/api/v1/events/groups/{group['group_id']}/events?limit=60", headers=headers).json()
    assert len(page['items']) == 60
    second = client.get(f"/api/v1/events/groups/{group['group_id']}/events", params={'cursor': page['next_cursor'], 'limit': 60}, headers=headers).json()
    assert len(second['items']) == 40
    assert not {row['event_id'] for row in page['items']} & {row['event_id'] for row in second['items']}


def test_legacy_policy_override_and_roi_filters_stay_readable(client, session_factory):
    from fa26ai42_backend.models import ConfigRevision, EventGroup, User
    headers = setup(client, session_factory)
    with session_factory.begin() as session:
        actor = session.scalar(select(User))
        session.add(ConfigRevision(scope='global', scope_public_id=None, revision=1, config_version='2.0.0',
            config={'grouping': {'window_seconds':30, 'active_freshness_seconds':15}}, checksum='legacy',
            is_active=True, created_by_user_id=actor.id))
    data = occurrence(base=datetime.now(UTC)-timedelta(seconds=100))
    insert(session_factory, data, occurrence(31, base=datetime.fromisoformat(data['timestamps']['started_at'])))
    with session_factory.begin() as session:
        # The historical helper can read an already attached record without merging it.
        event = session.scalar(select(Event).order_by(Event.id))
        assert attach_event(session, event).id == event.group_id
    assert len(client.get('/api/v1/events/groups',headers=headers,params={'roi_id':data['roi_id']}).json()['items']) == 2
    assert client.get('/api/v1/events/groups',headers=headers,params={'roi_id':str(uuid4())}).json()['items'] == []
    assert client.get(f'/api/v1/events/groups/{uuid4()}',headers=headers).status_code == 404


def test_gap_boundary_late_bridge_and_alias(client, session_factory):
    headers = setup(client, session_factory)
    base = datetime.now(UTC) - timedelta(hours=1)
    insert(session_factory, occurrence(0, base=base), occurrence(600, base=base), occurrence(1200.001, base=base))
    groups = client.get('/api/v1/events/groups', headers=headers).json()['items']
    assert sorted(row['event_count'] for row in groups) == [1, 2]
    original = {row['group_id'] for row in groups}
    insert(session_factory, occurrence(900, base=base))
    merged = client.get('/api/v1/events/groups', headers=headers).json()['items']
    assert len(merged) == 1 and merged[0]['event_count'] == 4
    for group_id in original:
        detail = client.get(f'/api/v1/events/groups/{group_id}', headers=headers)
        assert detail.status_code == 200
        assert detail.json()['group_id'] == merged[0]['group_id']
        assert detail.json()['requested_group_id'] == group_id




def test_handling_works_for_operator_and_single_event_refreshes_group(client, session_factory):
    headers = setup(client, session_factory)
    create_operator(session_factory)
    operator = login(client, 'operator')
    data = occurrence()
    insert(session_factory, data)
    assert client.get('/api/v1/events/groups').status_code == 401
    assert client.get('/api/v1/events/counts').status_code == 401
    result = client.patch(f"/api/v1/events/{data['event_id']}/handling", headers=operator,
                          json={'handling_status': 'false_alarm'})
    assert result.status_code == 200
    group = client.get('/api/v1/events/groups?chip=closed', headers=headers).json()['items'][0]
    assert group['pending_count'] == 0
    update = deepcopy(data)
    update['lifecycle'] = 'update'
    update['timestamps']['last_observed_at'] = (datetime.now(UTC) + timedelta(seconds=1)).isoformat()
    insert(session_factory, update)
    assert client.get(f"/api/v1/events/{data['event_id']}", headers=headers).json()['handling_status'] == 'false_alarm'




def test_cursor_is_signed_scoped_and_counts_use_full_database(client, session_factory):
    headers = setup(client, session_factory)
    base = datetime.now(UTC) - timedelta(days=4)
    insert(session_factory, *[occurrence(index * 601, base=base, level='LOW') for index in range(205)])
    page = client.get('/api/v1/events/groups?limit=200', headers=headers).json()
    assert len(page['items']) == 200 and page['next_cursor']
    counts = client.get('/api/v1/events/counts', headers=headers).json()
    assert counts['pending'] == {'group_count': 205, 'event_count': 205}
    assert counts['high']['group_count'] == 0
    second = client.get('/api/v1/events/groups', headers=headers, params={'limit': 200, 'cursor': page['next_cursor']}).json()
    assert len(second['items']) == 5
    assert client.get('/api/v1/events/groups', headers=headers, params={'cursor': page['next_cursor'] + 'x'}).status_code == 409
    assert client.get('/api/v1/events/groups', headers=headers, params={'cursor': page['next_cursor'], 'chip': 'closed'}).status_code == 409




def test_counts_midnight_today_keeps_whole_group_and_scopes_types(client, session_factory):
    headers = setup(client, session_factory)
    local_day = (datetime.now(UTC) + timedelta(hours=7)).replace(hour=0, minute=0, second=0, microsecond=0)
    midnight = local_day - timedelta(hours=7)
    before = occurrence(-60, base=midnight, level='CRITICAL')
    after = occurrence(60, base=midnight, level='LOW')
    other = occurrence(120, base=midnight, event_type='restricted')
    insert(session_factory, before, after, other)
    result = client.get('/api/v1/events/counts?event_type=intrusion', headers=headers).json()
    assert result['today'] == {'group_count': 1, 'event_count': 1}
    assert result['pending'] == {'group_count': 1, 'event_count': 2}
    rows = client.get('/api/v1/events/groups?chip=today&event_type=intrusion', headers=headers).json()['items']
    assert rows[0]['event_count'] == 2 and rows[0]['today_event_count'] == 1
    assert rows[0]['risk_level'] == 'CRITICAL'
    assert client.get('/api/v1/events/groups', params={'camera_id': str(uuid4())}, headers=headers).json()['items'] == []










def test_alias_cycle_is_bounded_and_cursor_expiry_is_rejected(client, session_factory, monkeypatch):
    from types import SimpleNamespace
    from fa26ai42_backend.api import event_groups as api
    from fa26ai42_backend.event_groups import canonical_group
    from fa26ai42_backend.models import EventGroup
    headers = setup(client, session_factory)
    base = datetime.now(UTC) - timedelta(hours=1)
    insert(session_factory, occurrence(base=base), occurrence(601, base=base))
    with session_factory.begin() as session:
        groups = session.scalars(select(EventGroup).order_by(EventGroup.id)).all()
        groups[0].merged_into_id, groups[1].merged_into_id = groups[1].id, groups[0].id
        session.flush()
        with pytest.raises(RuntimeError, match='Cycle'):
            canonical_group(session, groups[0])
        session.rollback()
    request = SimpleNamespace(app=client.app)
    policy = {'window_seconds': 600, 'active_freshness_seconds': 15}
    scope = api.scope_key('groups', policy, camera_id=None, roi_id=None, event_type=None, chip='pending')
    class OldClock:
        @staticmethod
        def now(_):
            return datetime.now(UTC) - timedelta(hours=1)
    with monkeypatch.context() as patch:
        patch.setattr(api, 'datetime', OldClock)
        expired = api.cursor_encode(request, {'scope': scope, 'after': []})
    assert client.get('/api/v1/events/groups', headers=headers, params={'cursor': expired}).status_code == 409
    malformed = api.cursor_encode(request, {'scope': scope, 'after': [1, 2, 'not-a-date', str(uuid4())]})
    assert client.get('/api/v1/events/groups', headers=headers, params={'cursor': malformed}).status_code == 409


def test_migration_refuses_to_remove_group_data_and_evidence_must_be_complete(client, session_factory):
    import runpy
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy.exc import DBAPIError, IntegrityError
    from fa26ai42_backend.models import EventEvidence
    setup(client, session_factory)
    insert(session_factory, occurrence())
    migration = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'migrations/versions/a13e20261125_event_groups_v1_3.py'))
    with session_factory.begin() as session:
        with pytest.raises(DBAPIError, match='Cannot downgrade'):
            with session.begin_nested():
                with Operations.context(MigrationContext.configure(session.connection())):
                    migration['downgrade']()
        record = session.scalar(select(Event))
        assert record.group_id is not None
        with pytest.raises(IntegrityError):
            with session.begin_nested():
                session.add(EventEvidence(event_id=record.id, full_snapshot_path='full.jpg',
                    bbox_at_capture={'x1': 0, 'y1': 0, 'x2': 10, 'y2': 10},
                    source_width=None, source_height=10, captured_at=datetime.now(UTC)))
                session.flush()


def test_distinct_camera_roi_keys_never_share_group(client, session_factory):
    from fa26ai42_backend.models import Camera, Roi
    headers = setup(client, session_factory)
    a = occurrence()
    b, c = deepcopy(a), deepcopy(a)
    with session_factory.begin() as session:
        original = session.scalar(select(Roi))
        camera = Camera(name='Nguồn độc lập', source_type='file', source_uri='samples/other.mp4', enabled=True)
        session.add(camera)
        session.flush()
        for payload, camera_key, name in ((b, original.camera_id, 'Vùng thứ hai'), (c, camera.id, 'Vùng nguồn khác')):
            roi = Roi(camera_id=camera_key, name=name, rule_type='intrusion', polygon=original.polygon,
                coordinate_space=original.coordinate_space, groups_watched=['people'], groups_forbidden=[],
                rule_parameters={}, enabled=True)
            session.add(roi)
            session.flush()
            payload['event_id'] = str(uuid4())
            payload['roi_id'] = str(roi.public_id)
            if payload is c:
                payload['camera_id'] = str(camera.public_id)
            payload['dedup_key'] = ':'.join(payload[key] for key in ('camera_id', 'roi_id', 'event_type', 'canonical_track_id'))
    insert(session_factory, a, b, c)
    rows = client.get('/api/v1/events/groups', headers=headers).json()['items']
    assert len(rows) == 3 and all(row['event_count'] == 1 for row in rows)
