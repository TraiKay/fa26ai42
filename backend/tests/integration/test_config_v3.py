"""Config3 CAS, preservation and read compatibility with stored older revisions."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import select

from fa26ai42_backend import configuration
from fa26ai42_backend.models import ConfigRevision, User
from fa26ai42_backend.runtime_export import build_runtime_snapshot
from tests.integration.test_configuration_api import seed_role, token_headers


@pytest.fixture(autouse=True)
def v3_defaults(monkeypatch):
    original = configuration.defaults

    def current_defaults():
        ai, events = original()
        events['schema_version'] = '3.0.0'
        events['timing']['cooldown_scope'] = 'camera_session_roi_event_type_track'
        return ai, events

    monkeypatch.setattr(configuration, 'defaults', current_defaults)


def body(config, expected=0, *, scope='global', target=None, version='3.0.0'):
    return {'scope': scope, 'scope_public_id': target, 'config_version': version,
            'expected_revision': expected, 'config': config}


def authenticate(client, factory):
    seed_role(factory, 'admin', 'admin')
    return token_headers(client, 'admin')


def test_v3_effective_cas_and_bidirectional_partial_writes_preserve_settings(client, session_factory):
    headers = authenticate(client, session_factory)
    response = client.get('/api/v1/config-revisions/effective', headers=headers)
    assert response.status_code == 200
    assert response.json()['config_version'] == '3.0.0'
    assert response.json()['effective_config']['timing']['cooldown_scope'] == 'camera_session_roi_event_type_track'
    initial = {'timing': {'debounce_seconds': .5}, 'behaviors': {'presence': {'threshold_seconds': 5}}}
    result = client.post('/api/v1/config-revisions', headers=headers, json=body(initial))
    assert result.status_code == 201
    assert result.json()['config_version'] == '3.0.0'
    result = client.post('/api/v1/config-revisions', headers=headers,
                         json=body({'risk': {'levels_by_event_type': {'intrusion': 'LOW'}}}, 1))
    assert result.status_code == 201
    assert result.json()['config']['timing'] == initial['timing']
    assert result.json()['config']['behaviors'] == initial['behaviors']
    result = client.post('/api/v1/config-revisions', headers=headers,
                         json=body({'behaviors': {'gathering': {'threshold_seconds': 5}}}, 2))
    assert result.status_code == 201
    current = result.json()['config']
    assert current['timing'] == initial['timing']
    assert current['risk']['levels_by_event_type']['intrusion'] == 'LOW'
    assert current['behaviors']['presence']['threshold_seconds'] == 5
    assert current['behaviors']['gathering']['threshold_seconds'] == 5
    behavior_read = client.get('/api/v1/config-revisions/behaviors?scope=global', headers=headers)
    assert behavior_read.status_code == 200
    assert behavior_read.json()['current_revision'] == 3
    assert behavior_read.json()['effective_config']['presence']['threshold_seconds'] == 5
    assert client.post('/api/v1/config-revisions', headers=headers,
                       json=body({'timing': {'debounce_seconds': 1}}, 2)).status_code == 409
    with session_factory() as session:
        assert len(session.scalars(select(ConfigRevision)).all()) == 3
        exported = build_runtime_snapshot(session)['overrides'][0]
        assert exported['config_version'] == '3.0.0' and exported['config'] == current


@pytest.mark.parametrize('version', ['1.1.0', '2.0.0', '2.1.0'])
def test_v3_scope_rejects_old_writers_without_changing_history(client, session_factory, version):
    headers = authenticate(client, session_factory)
    assert client.post('/api/v1/config-revisions', headers=headers,
                       json=body({'timing': {'debounce_seconds': .5}})).status_code == 201
    request = body({'timing': {'debounce_seconds': 2}}, 1, version=version)
    if version in ('2.0.0', '2.1.0'):
        request['config']['timing']['cooldown_scope'] = 'camera_roi_event_type'
    assert client.post('/api/v1/config-revisions', headers=headers, json=request).status_code == 409
    with session_factory() as session:
        records = session.scalars(select(ConfigRevision)).all()
        assert len(records) == 1 and records[0].config_version == '3.0.0'


def test_v3_upgrades_neutral_v21_revision_without_discarding_behavior_or_camera_values(client, session_factory):
    headers = authenticate(client, session_factory)
    old = {'timing': {'debounce_seconds': .5}, 'behaviors': {'presence': {'threshold_seconds': 5}}}
    with session_factory.begin() as session:
        actor = session.scalar(select(User))
        session.add(ConfigRevision(scope='global', scope_public_id=None, revision=1, config_version='2.1.0',
            config=old, checksum=configuration.config_checksum(old), is_active=True, created_by_user_id=actor.id))
    assert client.get('/api/v1/config-revisions/behaviors?scope=global', headers=headers).status_code == 200
    result = client.post('/api/v1/config-revisions', headers=headers,
                         json=body({'media': {'clip_enabled': False}}, 1))
    assert result.status_code == 201
    assert result.json()['config'] == {**old, 'media': {'clip_enabled': False}}
    with session_factory() as session:
        records = session.scalars(select(ConfigRevision).order_by(ConfigRevision.id)).all()
        assert records[0].config_version == '2.1.0' and records[0].config == old and not records[0].is_active
        assert records[1].config_version == '3.0.0' and records[1].is_active


def test_v3_requires_cas_and_rejects_region_scope_nonfinite_or_unknown_overrides(client, session_factory):
    headers = authenticate(client, session_factory)
    request = body({'timing': {'debounce_seconds': 1}})
    request.pop('expected_revision')
    assert client.post('/api/v1/config-revisions', headers=headers, json=request).status_code == 422
    for fragment in ({'timing': {'cooldown_scope': 'camera_roi_event_type'}},
                     {'timing': {'cooldown_seconds': -1}}, {'unknown': {}},
                     {'behaviors': {'presence': {'threshold_seconds': 0}}}):
        assert client.post('/api/v1/config-revisions', headers=headers, json=body(fragment)).status_code == 422
    with session_factory() as session:
        assert not session.scalars(select(ConfigRevision)).all()


def test_v3_first_write_race_has_one_cas_winner(client, session_factory):
    headers = authenticate(client, session_factory)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: client.post('/api/v1/config-revisions', headers=headers,
            json=body({'timing': {'debounce_seconds': .5}})).status_code, range(2)))
    assert sorted(results) == [201, 409]


def test_v3_scope_validation_preserves_camera_thresholds_and_roi_timing(client, session_factory):
    headers = authenticate(client, session_factory)
    camera = client.post('/api/v1/cameras', headers=headers,
                         json={'name': 'CAM IA3', 'source_type': 'file', 'source_uri': 'sample.mp4'}).json()
    roi = client.post(f"/api/v1/cameras/{camera['public_id']}/rois", headers=headers,
        json={'name': 'Cổng', 'rule_type': 'intrusion', 'polygon': [[0,0],[1,0],[0,1]],
              'coordinate_space': {'mode':'normalized','width':1,'height':1}, 'groups_watched':['people']}).json()
    target = camera['public_id']
    assert client.post('/api/v1/config-revisions', headers=headers,
        json=body({'detector': {'confidence_threshold': .4}}, scope='camera', target=target)).status_code == 201
    result = client.post('/api/v1/config-revisions', headers=headers,
        json=body({'behaviors': {'presence': {'threshold_seconds': 5}}}, 1, scope='camera', target=target))
    assert result.status_code == 201 and result.json()['config']['detector']['confidence_threshold'] == .4
    assert client.post('/api/v1/config-revisions', headers=headers,
        json=body({'timing': {'debounce_seconds': .5}}, scope='roi', target=roi['public_id'])).status_code == 201
    assert client.post('/api/v1/config-revisions', headers=headers,
        json=body({'tracker': {'track_high_threshold': .4}}, 1, scope='roi', target=roi['public_id'])).status_code == 422


def test_behavior_read_keeps_roi_opt_in_and_rejects_inconsistent_scope_targets(client, session_factory):
    headers = authenticate(client, session_factory)
    for query in ('scope=camera', 'scope=roi', f'scope=global&scope_public_id={uuid4()}'):
        assert client.get('/api/v1/config-revisions/behaviors?'+query, headers=headers).status_code == 422
    camera = client.post('/api/v1/cameras', headers=headers,
                         json={'name':'CAM compatibility', 'source_type':'file', 'source_uri':'sample.mp4'}).json()
    roi = client.post(f"/api/v1/cameras/{camera['public_id']}/rois", headers=headers,
        json={'name':'Bãi xe', 'rule_type':'intrusion', 'polygon':[[0,0],[1,0],[0,1]],
              'coordinate_space':{'mode':'normalized','width':1,'height':1}, 'groups_watched':['people']}).json()
    schedule = [{'days':[1,2,3,4,5,6,7], 'start':'00:00', 'end':'12:00'}]
    assert client.post('/api/v1/config-revisions', headers=headers,
        json=body({'behaviors':{'near_moto':{'enabled':True, 'schedules':schedule}}})).status_code == 201
    url = f"/api/v1/config-revisions/behaviors?scope=roi&scope_public_id={roi['public_id']}"
    initial = client.get(url, headers=headers)
    assert initial.status_code == 200 and initial.json()['current_revision'] == 0
    assert initial.json()['effective_config']['near_moto']['enabled'] is False
    assert initial.json()['effective_config']['near_moto']['schedules'] == schedule
    assert client.post('/api/v1/config-revisions', headers=headers,
        json=body({'behaviors':{'near_moto':{'enabled':True}}}, scope='roi', target=roi['public_id'])).status_code == 201
    enabled = client.get(url, headers=headers)
    assert enabled.status_code == 200 and enabled.json()['current_revision'] == 1
    assert enabled.json()['effective_config']['near_moto']['enabled'] is True


def test_legacy_v20_write_preserves_v21_behavior_and_stored_version(client, session_factory):
    headers = authenticate(client, session_factory)
    behavior = {'presence':{'threshold_seconds':5}, 'gathering':{'threshold_seconds':5}}
    initial = client.post('/api/v1/config-revisions', headers=headers,
        json=body({'timing':{'debounce_seconds':.5}, 'behaviors':behavior}, version='2.1.0'))
    assert initial.status_code == 201
    risk = {'levels_by_event_type':{'intrusion':'LOW'}}
    result = client.post('/api/v1/config-revisions', headers=headers,
        json=body({'risk':risk}, 1, version='2.0.0'))
    assert result.status_code == 201
    assert result.json()['config_version'] == '2.1.0'
    assert result.json()['config'] == {'risk':risk, 'behaviors':behavior}
    with session_factory() as session:
        old, current = session.scalars(select(ConfigRevision).order_by(ConfigRevision.id)).all()
        assert old.config['behaviors'] == behavior and not old.is_active
        assert current.config['behaviors'] == behavior and current.is_active


def test_v3_write_does_not_silently_drop_unrecognized_stored_roots(client, session_factory):
    headers = authenticate(client, session_factory)
    historical = {'obsolete_rule':{'threshold':7}, 'behaviors':{'presence':{'threshold_seconds':5}}}
    with session_factory.begin() as session:
        actor = session.scalar(select(User))
        session.add(ConfigRevision(scope='global', scope_public_id=None, revision=1, config_version='2.1.0',
            config=historical, checksum=configuration.config_checksum(historical), is_active=True, created_by_user_id=actor.id))
    response = client.post('/api/v1/config-revisions', headers=headers,
                           json=body({'timing':{'debounce_seconds':.5}}, 1))
    assert response.status_code == 422
    with session_factory() as session:
        records = session.scalars(select(ConfigRevision)).all()
        assert len(records) == 1 and records[0].config == historical and records[0].is_active
