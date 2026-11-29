from copy import deepcopy
from datetime import UTC, datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from fa26ai42_backend.models import Event, EventHandlingTransition
from tests.integration.test_dashboard_api import FakeEventUpdateBroker, FailingEventUpdateBroker, create_operator, login
from tests.integration.test_event_ingestion import seed_contract_references
from tests.integration.test_event_groups import occurrence
from tests.integration.test_individual_alert_compatibility import ingest


def record(client,factory,*,ended=True,handled=True,fresh=False):
    seed_contract_references(factory)
    client.app.state.event_update_broker=FakeEventUpdateBroker()
    headers=login(client,'admin')
    data=occurrence(base=datetime.now(UTC)-timedelta(seconds=0 if fresh else 60))
    ingest(factory,data)
    if ended:
        end=deepcopy(data)
        end['lifecycle']='end'
        end['timestamps']['ended_at']=end['timestamps']['last_observed_at']
        ingest(factory,end)
    url=f"/api/v1/events/{data['event_id']}"
    if handled:
        assert client.patch(url+'/handling',headers=headers,json={'handling_status':'resolved'}).status_code==200
    current=client.get(url,headers=headers).json()
    return headers,url,current,data


def match(headers,event):
    return {**headers,'If-Match':f'"{event["revision"]}"'}


def test_delete_hides_one_event_preserves_media_audit_and_replays_once(client,session_factory,tmp_path):
    headers,url,event,data=record(client,session_factory)
    other=occurrence()
    ingest(session_factory,other)
    client.app.state.settings.media_root=tmp_path
    snapshot=tmp_path/data['media']['snapshot_path']
    snapshot.parent.mkdir(parents=True)
    snapshot.write_bytes(b'\xff\xd8\xff\xd9')
    client.app.state.event_update_broker.published.clear()
    with session_factory() as session:
        audits=session.scalar(select(func.count()).select_from(EventHandlingTransition))
    for _ in range(2):
        response=client.delete(url,headers=match(headers,event))
        assert response.status_code==204 and response.content==b''
    current=client.get(url,headers=headers).json()
    assert current['hidden'] is True and current['revision']==event['revision']+1
    assert client.get(url+'/snapshot',headers=headers).content==snapshot.read_bytes()
    assert client.get(url+'/handling-transitions',headers=headers).status_code==200
    assert len(client.app.state.event_update_broker.published)==1
    with session_factory() as session:
        other_record=session.scalar(select(Event).where(Event.event_id==UUID(other['event_id'])))
        assert other_record.deleted_at is None and other_record.handling_status=='new'
        deleted=session.scalar(select(Event).where(Event.event_id==UUID(data['event_id'])))
        assert deleted.deleted_at is not None and deleted.deleted_by_user_id is not None
        assert session.scalar(select(func.count()).select_from(EventHandlingTransition))==audits


@pytest.mark.parametrize('value',['*','3','"0"','W/"3"','"1", "2"','"-1"','"12345678901234567890"'])
def test_delete_rejects_invalid_precondition(client,session_factory,value):
    headers,url,event,_=record(client,session_factory)
    assert client.delete(url,headers={**headers,'If-Match':value}).status_code==422


def test_delete_auth_admin_missing_precondition_and_missing_record(client,session_factory):
    headers,url,event,_=record(client,session_factory)
    assert client.delete(url).status_code==401
    create_operator(session_factory)
    assert client.delete(url,headers=match(login(client,'operator'),event)).status_code==403
    assert client.delete(url,headers=headers).status_code==428
    assert client.delete('/api/v1/events/'+str(uuid4()),headers=match(headers,event)).status_code==404


@pytest.mark.parametrize('reason',['pending','fresh','revision'])
def test_delete_checks_current_handling_freshness_and_revision(client,session_factory,reason):
    headers,url,event,_=record(client,session_factory,ended=reason!='fresh',handled=reason!='pending',fresh=reason=='fresh')
    auth=match(headers,event)
    if reason=='revision':
        auth={**headers,'If-Match':'"99999"'}
    assert client.delete(url,headers=auth).status_code==409
    with session_factory() as session:
        assert session.scalar(select(Event)).deleted_at is None


def test_concurrent_delete_is_idempotent_and_stream_failure_keeps_commit(client,session_factory):
    headers,url,event,_=record(client,session_factory)
    client.app.state.event_update_broker=FailingEventUpdateBroker()
    with ThreadPoolExecutor(2) as pool:
        result=list(pool.map(lambda _:client.delete(url,headers=match(headers,event)).status_code,range(2)))
    assert result==[204,204]
    current=client.get(url,headers=headers).json()
    assert current['hidden'] is True and current['revision']==event['revision']+1
