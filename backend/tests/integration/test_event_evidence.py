from copy import deepcopy
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from fa26ai42_backend.event_ingestion import EventContractError
from fa26ai42_backend.models import Event, EventEvidence
from tests.integration.test_dashboard_api import create_operator, login
from tests.integration.test_event_groups import insert, occurrence, setup


def with_evidence(data):
    result = deepcopy(data)
    result['attributes']['evidence'] = {
        'version': '1.0.0', 'full_snapshot_path': f"media/events/{result['event_id']}/full.jpg",
        'bbox_at_capture': {'x1': 10, 'y1': 20, 'x2': 70, 'y2': 90},
        'source_width': 160, 'source_height': 96,
        'captured_at': result['timestamps']['started_at'],
    }
    return result


def test_capture_descriptor_is_persisted_frozen_and_survives_omitted_update(client, session_factory):
    headers = setup(client, session_factory)
    data = with_evidence(occurrence(base=datetime.now(UTC) - timedelta(seconds=2)))
    insert(session_factory, data)
    with session_factory() as session:
        evidence = session.scalar(select(EventEvidence))
        assert evidence is not None
        assert evidence.bbox_at_capture == data['attributes']['evidence']['bbox_at_capture']
    update = deepcopy(data)
    update['lifecycle'] = 'update'
    update['timestamps']['last_observed_at'] = datetime.now(UTC).isoformat()
    update['object']['bbox']['x1'] += 5
    del update['attributes']['evidence']
    insert(session_factory, update)
    current = client.get(f"/api/v1/events/{data['event_id']}", headers=headers).json()
    assert current['metadata']['attributes']['evidence'] == data['attributes']['evidence']
    assert current['bbox'] != current['metadata']['attributes']['evidence']['bbox_at_capture']
    update['timestamps']['last_observed_at'] = (datetime.now(UTC) + timedelta(seconds=1)).isoformat()
    update['attributes']['evidence'] = {**data['attributes']['evidence'], 'source_width': 200}
    with pytest.raises(EventContractError):
        insert(session_factory, update)


def test_full_snapshot_and_clip_require_login_and_serve_ranges(client, session_factory, tmp_path):
    headers = setup(client, session_factory)
    create_operator(session_factory)
    data = with_evidence(occurrence())
    data['media']['clip_path'] = f"media/events/{data['event_id']}/clip.mp4"
    insert(session_factory, data)
    client.app.state.settings.media_root = tmp_path
    descriptor = data['attributes']['evidence']
    full = tmp_path / descriptor['full_snapshot_path']
    full.parent.mkdir(parents=True)
    full.write_bytes(b'\xff\xd8\xff\xd9')
    clip = tmp_path / data['media']['clip_path']
    clip.write_bytes(bytes(range(100)))
    for suffix in ('full-snapshot', 'clip', 'deliveries'):
        assert client.get(f"/api/v1/events/{data['event_id']}/{suffix}").status_code == 401
    for username in ('admin', 'operator'):
        auth = login(client, username)
        response = client.get(f"/api/v1/events/{data['event_id']}/full-snapshot", headers=auth)
        assert response.status_code == 200 and response.content == full.read_bytes()
        assert 'no-store' in response.headers['cache-control']
        ranged = client.get(f"/api/v1/events/{data['event_id']}/clip", headers={**auth, 'Range': 'bytes=10-19'})
        assert ranged.status_code == 206 and ranged.content == bytes(range(10, 20))
        assert ranged.headers['content-type'] == 'video/mp4'
        assert ranged.headers['content-range'] == 'bytes 10-19/100'
    assert client.get(f"/api/v1/events/{data['event_id']}/clip", headers={**headers, 'Range': 'bytes=500-600'}).status_code == 416


@pytest.mark.parametrize('path', ['../full.jpg', '/full.jpg', 'C:/full.jpg', 'full.png'])
def test_invalid_profile_is_rejected_before_event_insert(client, session_factory, path):
    setup(client, session_factory)
    data = with_evidence(occurrence())
    data['attributes']['evidence']['full_snapshot_path'] = path
    with pytest.raises(EventContractError):
        insert(session_factory, data)
    with session_factory() as session:
        assert session.scalar(select(Event)) is None


@pytest.mark.parametrize('change', [
    {'source_width': 0}, {'source_width': 40}, {'bbox_at_capture': {'x1': 10, 'y1': 20, 'x2': 10, 'y2': 90}},
    {'captured_at': '2020-01-01T00:00:00Z'},
])
def test_capture_must_match_start_and_source_geometry(client, session_factory, change):
    setup(client, session_factory)
    data = with_evidence(occurrence())
    data['attributes']['evidence'].update(change)
    with pytest.raises(EventContractError):
        insert(session_factory, data)


def test_deliveries_are_scoped_paginated_and_do_not_expose_channel_secrets(client, session_factory):
    from fa26ai42_backend.models import AlertChannel, AlertDelivery
    headers = setup(client, session_factory)
    create_operator(session_factory)
    data, other = occurrence(), occurrence()
    insert(session_factory, data, other)
    with session_factory.begin() as session:
        events = session.scalars(select(Event).order_by(Event.id)).all()
        for index in range(3):
            channel = AlertChannel(name=f'Kênh {index}', channel_type='email', settings={'token': 'DO_NOT_LEAK'}, secret_ref='PRIVATE_SECRET')
            session.add(channel)
            session.flush()
            for event in events:
                session.add(AlertDelivery(event_id=event.id, channel_id=channel.id, status='failed',
                    attempt_count=1, last_error_code='DO_NOT_LEAK'))
    auth = login(client, 'operator')
    url = f"/api/v1/events/{data['event_id']}/deliveries"
    first = client.get(url, headers=auth, params={'limit': 2})
    assert first.status_code == 200 and len(first.json()['items']) == 2
    assert 'DO_NOT_LEAK' not in first.text and 'PRIVATE_SECRET' not in first.text
    assert all(row['event_id'] == data['event_id'] for row in first.json()['items'])
    assert all(row['last_error_code'] == 'delivery_error' for row in first.json()['items'])
    last = client.get(url, headers=auth, params={'limit': 2, 'cursor': first.json()['next_cursor']}).json()
    assert len(last['items']) == 1 and last['next_cursor'] is None
    assert not {row['delivery_ref'] for row in first.json()['items']} & {row['delivery_ref'] for row in last['items']}
    assert client.get(f"/api/v1/events/{other['event_id']}/deliveries", headers=auth,
                      params={'cursor': first.json()['next_cursor']}).status_code == 409
    assert client.get(f'/api/v1/events/{uuid4()}/deliveries', headers=headers).status_code == 404


def test_missing_corrupt_and_unfinished_media_return_safe_404(client, session_factory, tmp_path):
    from sqlalchemy import update
    headers = setup(client, session_factory)
    data = with_evidence(occurrence())
    insert(session_factory, data)
    client.app.state.settings.media_root = tmp_path
    for suffix in ('full-snapshot', 'clip'):
        assert client.get(f"/api/v1/events/{data['event_id']}/{suffix}", headers=headers).status_code == 404
        assert client.get(f"/api/v1/events/{uuid4()}/{suffix}", headers=headers).status_code == 404
    for path in ('../private.mp4', '/private.mp4', 'clip.part', 'C:/private.mp4'):
        with session_factory.begin() as session:
            session.execute(update(Event).values(clip_path=path))
            session.execute(update(EventEvidence).values(full_snapshot_path='../private.jpg'))
        for suffix in ('full-snapshot', 'clip'):
            result = client.get(f"/api/v1/events/{data['event_id']}/{suffix}", headers=headers)
            assert result.status_code == 404 and 'private' not in result.text
    with session_factory.begin() as session:
        session.execute(update(Event).values(clip_path='not-finished.mp4'))
    assert client.get(f"/api/v1/events/{data['event_id']}/clip", headers=headers).status_code == 404


def test_risk_policy_is_validated_frozen_and_preserved(client, session_factory):
    headers = setup(client, session_factory)
    data = occurrence(base=datetime.now(UTC) - timedelta(seconds=2))
    policy = {'version':'1.0.0','mode':'manual_per_type','event_type':'intrusion',
              'level':'HIGH','configuration_checksum':'a' * 64}
    data['attributes']['risk_policy'] = policy
    invalid = deepcopy(data)
    invalid['attributes']['risk_policy']['event_type'] = 'loitering'
    with pytest.raises(EventContractError):
        insert(session_factory, invalid)
    insert(session_factory, data)
    update = deepcopy(data)
    update['lifecycle'] = 'update'
    update['timestamps']['last_observed_at'] = datetime.now(UTC).isoformat()
    del update['attributes']['risk_policy']
    insert(session_factory, update)
    result = client.get(f"/api/v1/events/{data['event_id']}", headers=headers).json()
    assert result['metadata']['attributes']['risk_policy'] == policy
    update['risk'] = {'score': 90, 'level':'CRITICAL', 'factors':{}}
    with pytest.raises(EventContractError):
        insert(session_factory, update)


def test_inconsistent_evidence_table_does_not_get_silently_overwritten(client, session_factory):
    from sqlalchemy import update
    setup(client, session_factory)
    data = with_evidence(occurrence(base=datetime.now(UTC) - timedelta(seconds=2)))
    insert(session_factory, data)
    with session_factory.begin() as session:
        session.execute(update(EventEvidence).values(source_width=200))
    update = deepcopy(data)
    update['lifecycle'] = 'update'
    update['timestamps']['last_observed_at'] = datetime.now(UTC).isoformat()
    with pytest.raises(EventContractError):
        insert(session_factory, update)


def test_even_a_stored_temporary_mp4_path_is_never_served(client, session_factory, tmp_path):
    headers = setup(client, session_factory)
    data = occurrence()
    data['media']['clip_path'] = 'events/clip.part.mp4'
    insert(session_factory, data)
    client.app.state.settings.media_root = tmp_path
    partial = tmp_path / 'events/clip.part.mp4'
    partial.parent.mkdir(parents=True)
    partial.write_bytes(b'file still being written')
    assert client.get(f"/api/v1/events/{data['event_id']}/clip", headers=headers).status_code == 404
