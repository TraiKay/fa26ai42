"""Individual alert feed uses original identities, SQL counts and scoped cursors."""
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from fa26ai42_backend.event_groups import attach_event
from fa26ai42_backend.event_ingestion import EventIngestionService, default_event_schema_path
from fa26ai42_backend.models import BehaviorOccurrence, Camera, Event, EventGroup, Roi, User
from tests.integration.legacy_alert_fixtures import stored_group_tombstone
from tests.integration.test_dashboard_api import login
from tests.integration.test_event_groups import occurrence
from tests.integration.test_event_ingestion import seed_contract_references


@pytest.fixture()
def auth(client, session_factory):
    from fa26ai42_backend.api.alerts import router
    if '/api/v1/alerts' not in client.app.openapi()['paths']:
        client.app.include_router(router, prefix='/api/v1')
        client.app.openapi_schema = None
    seed_contract_references(session_factory)
    return login(client, 'admin')


def security(factory, *, at=None, level='HIGH', kind='intrusion', identifier=None,
             session_id=None, handled=None, ended=False, legacy=False):
    payload = occurrence(base=at or datetime.now(UTC), level=level, event_type=kind)
    if identifier:
        payload['event_id'] = str(identifier)
    if session_id:
        payload['canonical_track_id'] = f'{session_id}:8'
        payload['dedup_key'] = ':'.join(payload[key] for key in ('camera_id','roi_id','event_type','canonical_track_id'))
    with factory.begin() as db:
        service = EventIngestionService(default_event_schema_path())
        service.ingest(db, payload)
        event = db.scalar(select(Event).where(Event.event_id==UUID(payload['event_id'])))
        if legacy:
            attach_event(db,event)
        if handled:
            event.handling_status = handled
            event.handled_by_user_id = db.scalar(select(User.id))
            event.handled_at = datetime.now(UTC)
        if ended:
            event.status = 'ended'
            event.ended_at = event.last_observed_at
    return payload


def behavior(factory, *, at=None, level='HIGH', kind='long_presence', identifier=None,
             session_id=None, handled=None, ended=False):
    at = at or datetime.now(UTC)
    identifier, session_id = identifier or uuid4(), session_id or uuid4()
    with factory.begin() as db:
        camera = db.scalar(select(Camera))
        roi = db.scalar(select(Roi)) if kind=='person_near_moto' else None
        people = [f'{session_id}:{number}' for number in range(1,4 if kind=='gathering' else 2)]
        group = str(uuid4()) if kind=='gathering' else None
        event = BehaviorOccurrence(occurrence_id=identifier,camera_id=camera.id,roi_id=roi.id if roi else None,
            camera_session_id=session_id,kind=kind,subject_key=group or str(identifier),status='ended' if ended else 'active',
            present_since=at-timedelta(seconds=60),started_at=at,last_observed_at=at,ended_at=at if ended else None,
            observed_duration_ms=60000,risk_level=level,sequence=1,config_checksum='a'*64,
            details={'person_track_ids':people,'vehicle_track_id':f'{session_id}:9' if roi else None,
                     'group_id':group,'end_reason':'missing' if ended else None})
        if handled:
            event.handling_status = handled
            event.handled_by_user_id = db.scalar(select(User.id))
            event.handled_at = at
        db.add(event)
    return str(identifier)


def test_source_kind_and_naive_range_validation_is_strict():
    from fa26ai42_backend.api.alerts import AlertFilters
    for params in ({'source':'security_event','kind':'gathering'},
                   {'source':'behavior_occurrence','kind':'intrusion'},
                   {'from_time':datetime(2026,11,29)},
                   {'from_time':datetime.now(UTC),'to_time':datetime.now(UTC)-timedelta(seconds=1)}):
        with pytest.raises(ValueError):
            AlertFilters(**params)


def test_feed_auth_empty_and_all_contract_fields(client,session_factory,auth):
    assert client.get('/api/v1/alerts').status_code==401
    assert client.get('/api/v1/alerts/counts').status_code==401
    empty=client.get('/api/v1/alerts',headers=auth).json()
    assert empty['items']==[] and empty['next_cursor'] is None
    data=security(session_factory)
    rows=client.get('/api/v1/alerts',headers=auth).json()['items']
    assert len(rows)==1 and rows[0]['event_id']==data['event_id']
    assert rows[0]['subject_type']=='security_event' and rows[0]['subject_id']==data['event_id']
    assert rows[0]['occurrence_id'] is None and rows[0]['camera_session_id'] is None
    assert rows[0]['camera_name']==rows[0]['roi_name']=='Cổng sau'
    assert rows[0]['revision']==1 and rows[0]['hidden'] is False
    assert rows[0]['object_class']=='person' and rows[0]['person_track_ids']==[]
    assert rows[0]['present_since'] is rows[0]['observed_duration_ms'] is rows[0]['handled_at'] is None
    assert 'snapshot_path' not in rows[0] and 'metadata' not in rows[0]


def test_source_uuid_collision_stays_two_rows_and_cursor_disambiguates(client,session_factory,auth):
    identifier=uuid4(); at=datetime.now(UTC)-timedelta(seconds=20)
    security(session_factory,at=at,identifier=identifier)
    behavior(session_factory,at=at,identifier=identifier,kind='gathering')
    first=client.get('/api/v1/alerts',headers=auth,params={'limit':1}).json()
    assert first['items'][0]['subject_type']=='behavior_occurrence'
    assert first['items'][0]['group_id'] is not None and len(first['items'][0]['person_track_ids'])==3
    second=client.get('/api/v1/alerts',headers=auth,params={'limit':1,'cursor':first['next_cursor']}).json()
    assert second['items'][0]['subject_type']=='security_event' and second['next_cursor'] is None
    counts=client.get('/api/v1/alerts/counts',headers=auth).json()
    assert counts['all']==counts['pending']==2


def test_security_and_behavior_filters_use_exact_identity(client,session_factory,auth):
    session_id=uuid4(); at=datetime.now(UTC)-timedelta(minutes=1)
    security(session_factory,at=at,session_id=session_id,level='MEDIUM')
    behavior(session_factory,at=at+timedelta(seconds=1),session_id=session_id,kind='person_near_moto')
    behavior(session_factory,at=at+timedelta(seconds=2),kind='gathering')
    for params, expected in (({'camera_session_id':str(session_id)},2),
                             ({'source':'security_event','risk_level':'MEDIUM'},1),
                             ({'kind':'person_near_moto'},1),
                             ({'source':'behavior_occurrence'},2),
                             ({'camera_id':str(uuid4())},0),({'roi_id':str(uuid4())},0),
                             ({'from_time':at.isoformat(),'to_time':(at+timedelta(seconds=2)).isoformat()},2)):
        response=client.get('/api/v1/alerts',headers=auth,params=params)
        assert response.status_code==200 and len(response.json()['items'])==expected
    with session_factory() as db:
        camera_id=str(db.scalar(select(Camera.public_id)));roi_id=str(db.scalar(select(Roi.public_id)))
    assert len(client.get('/api/v1/alerts',headers=auth,params={'camera_id':camera_id,'roi_id':roi_id}).json()['items'])==2
    for params in ({'source':'security_event','kind':'gathering'},{'from_time':'2026-11-29T12:00:00'},
                   {'from_time':at.isoformat(),'to_time':at.isoformat()},{'limit':101}):
        assert client.get('/api/v1/alerts',headers=auth,params=params).status_code==422


def test_counts_use_own_risk_handling_and_full_filtered_scope(client,session_factory,auth):
    now=datetime.now(UTC)
    security(session_factory,at=now-timedelta(seconds=2),level='LOW')
    security(session_factory,at=now-timedelta(seconds=1),level='HIGH',handled='resolved')
    behavior(session_factory,at=now-timedelta(seconds=3),level='CRITICAL')
    behavior(session_factory,at=now-timedelta(seconds=40),level='HIGH',handled='false_alarm',ended=True)
    for chip in ('pending','high','closed','all'):
        data=client.get('/api/v1/alerts/counts',headers=auth,params={'chip':chip}).json()
        assert (data['pending'],data['high'],data['closed'],data['all'])==(2,1,2,4)
        assert data['ongoing']==3 and data['top_ongoing_alert']['subject_type']=='behavior_occurrence'
        assert data['top_ongoing_alert']['risk_level']=='CRITICAL'
        assert data['timezone']=='Asia/Saigon'
    for chip,expected in (('pending',2),('high',1),('closed',2),('all',4)):
        assert len(client.get('/api/v1/alerts',headers=auth,params={'chip':chip}).json()['items'])==expected
    counts=client.get('/api/v1/alerts/counts',headers=auth,params={'source':'security_event','handling_status':'resolved'}).json()
    assert counts['all']==counts['closed']==1 and counts['pending']==counts['high']==0


def test_today_uses_vietnam_midnight_and_ongoing_excludes_future_or_stale(client,session_factory,auth,monkeypatch):
    from fa26ai42_backend.api import alerts
    now=datetime(2026,11,29,17,0,0,tzinfo=UTC)
    class Clock:
        @staticmethod
        def now(_): return now
    monkeypatch.setattr(alerts,'datetime',Clock)
    security(session_factory,at=now-timedelta(seconds=1))
    security(session_factory,at=now)
    behavior(session_factory,at=now+timedelta(seconds=1))
    behavior(session_factory,at=now-timedelta(seconds=20))
    data=client.get('/api/v1/alerts/counts',headers=auth).json()
    assert data['today']==2 and data['ongoing']==2
    assert datetime.fromisoformat(data['today_start'])==now
    assert len(client.get('/api/v1/alerts',headers=auth,params={'chip':'today'}).json()['items'])==2


def test_hidden_events_and_legacy_alias_tombstones_can_be_hydrated(client,session_factory,auth):
    session_id=uuid4()
    first=security(session_factory,session_id=session_id,legacy=True)
    with session_factory() as db:
        group=db.scalar(select(EventGroup));group_id=str(group.public_id)
    stored_group_tombstone(session_factory,group_id)
    second=security(session_factory)
    with session_factory.begin() as db:
        record=db.scalar(select(Event).where(Event.event_id==UUID(second['event_id'])))
        record.deleted_at=datetime.now(UTC);record.deleted_by_user_id=db.scalar(select(User.id))
    assert client.get('/api/v1/alerts',headers=auth).json()['items']==[]
    assert client.get('/api/v1/alerts/counts',headers=auth).json()['all']==0
    items=client.get('/api/v1/alerts',headers=auth,params={'chip':'all','include_hidden':True}).json()['items']
    assert len(items)==2 and all(item['hidden'] for item in items)
    exact=client.get('/api/v1/alerts',headers=auth,params={'include_hidden':True,'camera_session_id':str(session_id)}).json()['items']
    assert len(exact)==1 and exact[0]['event_id']==first['event_id']
    assert client.get('/api/v1/alerts/counts',headers=auth,params={'include_hidden':True}).json()['all']==2


def test_more_than_200_independent_rows_paginate_without_duplicates(client,session_factory,auth):
    base=datetime.now(UTC)-timedelta(hours=1)
    service=EventIngestionService(default_event_schema_path())
    with session_factory.begin() as db:
        for index in range(205):
            service.ingest(db,occurrence(index,base=base))
    cursor=None; ids=[]
    while True:
        params={'limit':80}
        if cursor:params['cursor']=cursor
        page=client.get('/api/v1/alerts',headers=auth,params=params).json()
        ids.extend((item['subject_type'],item['subject_id']) for item in page['items'])
        cursor=page['next_cursor']
        if not cursor:break
    assert len(ids)==len(set(ids))==205
    assert client.get('/api/v1/alerts/counts',headers=auth).json()['pending']==205


def test_cursor_is_signed_scoped_and_validates_entire_after_tuple(client,session_factory,auth):
    from fa26ai42_backend.api import alerts
    from fa26ai42_backend.api.event_groups import cursor_decode,cursor_encode
    security(session_factory);behavior(session_factory)
    first=client.get('/api/v1/alerts',headers=auth,params={'limit':1}).json()
    cursor=first['next_cursor']
    assert client.get('/api/v1/alerts',headers=auth,params={'cursor':cursor+'bad'}).status_code==409
    assert client.get('/api/v1/alerts',headers=auth,params={'cursor':cursor,'source':'security_event'}).status_code==409
    request=SimpleNamespace(app=client.app)
    filters=alerts.AlertFilters()
    scope=alerts.cursor_scope(filters,datetime.now(UTC))
    for after in (None,[],['bad','security_event',str(uuid4())],
                  [datetime.now(UTC).isoformat(),'wrong',str(uuid4())],
                  [datetime.now(UTC).isoformat(),'security_event','bad']):
        malformed=cursor_encode(request,{'scope':scope,'after':after})
        assert client.get('/api/v1/alerts',headers=auth,params={'cursor':malformed}).status_code==409


def test_update_and_end_replay_never_add_feed_rows(client,session_factory,auth):
    data=security(session_factory)
    service=EventIngestionService(default_event_schema_path())
    update=deepcopy(data);update['lifecycle']='update'
    update['timestamps']['last_observed_at']=(datetime.fromisoformat(data['timestamps']['started_at'])+timedelta(seconds=1)).isoformat()
    end=deepcopy(update);end['lifecycle']='end';end['timestamps']['ended_at']=update['timestamps']['last_observed_at']
    with session_factory.begin() as db:
        for payload in (data,update,update,end,end):service.ingest(db,payload)
    rows=client.get('/api/v1/alerts',headers=auth).json()['items']
    assert len(rows)==1 and rows[0]['event_id']==data['event_id'] and rows[0]['status']=='ended'
