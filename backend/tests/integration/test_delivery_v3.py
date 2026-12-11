from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from fa26ai42_backend.alert_config import load_alert_policy
from fa26ai42_backend.alert_deliveries import DeliveryClaim, DeliveryWorker, SendDelay, SendResult
from fa26ai42_backend.alert_dispatch import AlertDispatcher
from fa26ai42_backend.delivery_history import list_subject_deliveries
from fa26ai42_backend.event_ingestion import EventIngestionService, default_event_schema_path
from fa26ai42_backend.models import AlertChannel, AlertDelivery, BehaviorOccurrence, Camera, Event
from tests.integration.test_event_ingestion import admin_headers, read_example, seed_contract_references


def queue_external(factory, *, channel_type='telegram'):
    with factory.begin() as session:
        channel=AlertChannel(name='External queue',channel_type=channel_type,enabled=True)
        session.add(channel)
        session.flush()
        delivery=AlertDelivery(channel_id=channel.id,status='pending')
        session.add(delivery)
        session.flush()
        return delivery.id


def state(factory,key):
    with factory() as session:
        item=session.get(AlertDelivery,key)
        return item.status,item.attempt_count,item.next_attempt_at,item.sent_at,item.last_error_code


@pytest.mark.parametrize('outcome',[SendResult.UNCERTAIN,'exception'])
def test_unknown_external_outcome_stays_uncertain_without_automatic_retry(session_factory,outcome):
    key=queue_external(session_factory)
    now=datetime.now(UTC)
    worker=DeliveryWorker(session_factory,load_alert_policy(),lambda:now)
    def send(*_):
        if outcome=='exception':
            raise RuntimeError('private provider credentials must not be logged')
        return outcome
    assert worker.run_once(send)
    assert state(session_factory,key)==('uncertain',1,None,None,'delivery_outcome_uncertain')
    assert not worker.run_once(lambda *_:pytest.fail('uncertain must not resend'))


def test_expired_external_lease_never_resends_but_other_event_can_progress(session_factory):
    key=queue_external(session_factory)
    now=datetime.now(UTC)
    with session_factory.begin() as session:
        first=session.get(AlertDelivery,key)
        first.status='sending'
        first.attempt_count=1
        first.next_attempt_at=now-timedelta(seconds=1)
        other=AlertDelivery(channel_id=first.channel_id,status='pending',next_attempt_at=now)
        session.add(other)
        session.flush()
        other_key=other.id
    worker=DeliveryWorker(session_factory,load_alert_policy(),lambda:now)
    assert worker.run_once(lambda *_:pytest.fail('expired external lease must not resend'))
    assert state(session_factory,key)==('uncertain',1,None,None,'delivery_outcome_uncertain')
    assert worker.run_once(lambda claim,_:SendResult.SENT if claim.delivery_id==other_key else pytest.fail('wrong subject'))
    assert state(session_factory,other_key)[0]=='sent'
    # Original same-attempt success may resolve uncertainty, without a second send.
    with session_factory() as session:
        channel_id=session.get(AlertDelivery,key).channel_id
    worker._complete(DeliveryClaim(key,None,channel_id,1),SendResult.UNCERTAIN)
    assert state(session_factory,key)[0]=='uncertain'
    worker._complete(DeliveryClaim(key,None,channel_id,1),SendResult.SENT)
    assert state(session_factory,key)==('sent',1,None,now,None)


def test_known_rejection_and_quota_retry_same_logical_external_delivery(session_factory):
    key=queue_external(session_factory)
    now=datetime.now(UTC)
    current=now
    worker=DeliveryWorker(session_factory,load_alert_policy(),lambda:current)
    assert worker.run_once(lambda *_:SendDelay(5,attempted=False))
    assert state(session_factory,key)[:3]==('rate_limited',0,now+timedelta(seconds=5))
    current+=timedelta(seconds=5)
    assert worker.run_once(lambda *_:SendResult.TEMPORARY_FAILURE)
    assert state(session_factory,key)[0]=='pending'
    current+=timedelta(seconds=5)
    assert worker.run_once(lambda *_:SendResult.SENT)
    assert state(session_factory,key)[:2]==('sent',2)
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(AlertDelivery))==1


def behavior(factory):
    with factory.begin() as session:
        camera=session.scalar(select(Camera))
        at=datetime.now(UTC)
        session_id=uuid4()
        occurrence=BehaviorOccurrence(occurrence_id=uuid4(),camera_id=camera.id,roi_id=None,camera_session_id=session_id,
            kind='long_presence',subject_key=f'{session_id}:3',status='active',present_since=at-timedelta(seconds=60),
            started_at=at,last_observed_at=at,observed_duration_ms=60000,risk_level='HIGH',handling_status='new',
            sequence=1,config_checksum='a'*64,details={'person_track_ids':[f'{session_id}:3'],
            'vehicle_track_id':None,'group_id':None,'end_reason':None})
        session.add(occurrence)
        session.flush()
        return occurrence.id,occurrence.occurrence_id


def test_behavior_delivery_history_uses_original_occurrence_and_scoped_cursor(client,session_factory):
    seed_contract_references(session_factory)
    key,occurrence_id=behavior(session_factory)
    headers=admin_headers(client)
    with session_factory.begin() as session:
        for index in range(2):
            channel=AlertChannel(name=f'Behavior {index}',channel_type='telegram')
            session.add(channel)
            session.flush()
            session.add(AlertDelivery(channel_id=channel.id,behavior_occurrence_id=key,status='uncertain',
                                      last_error_code='delivery_outcome_uncertain'))
    request=SimpleNamespace(app=client.app)
    with session_factory() as session:
        first=list_subject_deliveries(request,session,occurrence_id=occurrence_id,limit=1)
        assert len(first.items)==1 and first.next_cursor
        assert first.items[0].occurrence_id==occurrence_id and first.items[0].subject_type=='behavior_occurrence'
        second=list_subject_deliveries(request,session,occurrence_id=occurrence_id,limit=1,cursor=first.next_cursor)
        assert len(second.items)==1 and second.next_cursor is None
        assert second.items[0].delivery_ref!=first.items[0].delivery_ref
        with pytest.raises(HTTPException) as error:
            list_subject_deliveries(request,session,occurrence_id=uuid4())
        assert error.value.status_code==404
    channel_id=first.items[0].delivery_ref
    with session_factory() as session:
        channel=session.scalar(select(AlertChannel).order_by(AlertChannel.id))
        response=client.get(f'/api/v1/alert-channels/{channel.public_id}/deliveries',headers=headers)
    row=response.json()['items'][0]
    assert row['subject_type']=='behavior_occurrence' and row['occurrence_id']==str(occurrence_id)
    assert row['event_id'] is None and row['status']=='uncertain'


def test_dispatch_requires_public_origin_and_links_each_original_subject(client,session_factory,monkeypatch):
    seed_contract_references(session_factory)
    start=read_example('event-start-v1.json')
    with session_factory.begin() as session:
        channel=AlertChannel(name='Subject links',channel_type='telegram')
        session.add(channel)
        session.flush()
        channel_key=channel.id
        EventIngestionService(default_event_schema_path()).ingest(session,start)
        event_key=session.scalar(select(Event.id))
    behavior_key,occurrence_id=behavior(session_factory)
    settings=client.app.state.settings
    redis=Mock()
    redis.eval.return_value=0
    dispatcher=AlertDispatcher(session_factory,redis,settings,load_alert_policy())
    assert dispatcher.send(DeliveryClaim(1,event_key,channel_key,1),10)==SendResult.CONFIGURATION_MISSING
    redis.eval.assert_not_called()
    sent=Mock(return_value=SendResult.SENT)
    monkeypatch.setattr('fa26ai42_backend.alert_dispatch.send_telegram',sent)
    settings=settings.model_copy(update={'dashboard_public_base_url':'https://dashboard.example.test'})
    dispatcher=AlertDispatcher(session_factory,redis,settings,load_alert_policy())
    assert dispatcher.send(DeliveryClaim(1,event_key,channel_key,1),10)==SendResult.SENT
    assert f"https://dashboard.example.test/events?event={start['event_id']}" in sent.call_args.args[2].text
    assert dispatcher.send(DeliveryClaim(2,None,channel_key,1,behavior_key),10)==SendResult.SENT
    assert f'https://dashboard.example.test/events?view=behaviors&occurrence={occurrence_id}' in sent.call_args.args[2].text
    assert dispatcher.send(DeliveryClaim(3,None,channel_key,1,-999),10)==SendResult.PERMANENT_FAILURE
