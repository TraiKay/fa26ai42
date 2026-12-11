import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from redis.asyncio import Redis
from sqlalchemy import func, select, update

from fa26ai42_backend.behavior_ingestion import BehaviorIngestion
from fa26ai42_backend.event_ingestion import EventIngestionService, default_event_schema_path
from fa26ai42_backend.event_realtime import EventUpdatePublishError
from fa26ai42_backend.models import BehaviorHandlingTransition, BehaviorOccurrence, Event
from fa26ai42_backend.redis_behaviors import RedisBehaviorConsumer
from tests.integration.test_dashboard_api import login
from tests.integration.test_event_ingestion import read_example, seed_contract_references


def behavior_start(*, track=3, session_id=None):
    now = datetime.now(UTC)
    session_id = session_id or uuid4()
    return {'schema_version':'1.0.0','kind':'long_presence','lifecycle':'start','sequence':1,
            'occurrence_id':str(uuid4()),'camera_id':read_example('event-start-v1.json')['camera_id'],
            'camera_session_id':str(session_id),'roi_id':None,'subject_key':f'{session_id}:{track}',
            'person_track_ids':[f'{session_id}:{track}'],'vehicle_track_id':None,'group_id':None,
            'present_since':(now-timedelta(seconds=60)).isoformat(),'started_at':now.isoformat(),
            'last_observed_at':now.isoformat(),'ended_at':None,'end_reason':None,'observed_duration_ms':60000,
            'risk_level':'HIGH','config_checksum':'a'*64,'media':{'snapshot_path':None,'clip_path':None}}


class TypedBroker:
    def __init__(self, references=()):
        self.references = references
        self.received_cursor = None
        self.published = []
        self.failing = False

    def iter_subjects(self, cursor):
        self.received_cursor = cursor
        yield None, None, None
        yield from self.references

    def publish_behavior(self, identifier):
        self.published.append(identifier)
        if self.failing:
            raise EventUpdatePublishError('private')
        return '1-0'


def test_shared_sse_reads_exact_behavior_and_security_records(client, session_factory):
    seed_contract_references(session_factory)
    security = read_example('event-start-v1.json')
    behavior = behavior_start()
    with session_factory.begin() as session:
        EventIngestionService(default_event_schema_path()).ingest(session,security)
        BehaviorIngestion().ingest(session,behavior)
    references = [('1-0','security_event',UUID(security['event_id'])),
                  ('2-0','behavior_occurrence',UUID(behavior['occurrence_id'])),
                  ('3-0','security_event',uuid4()),('4-0','behavior_occurrence',uuid4()),('5-0','unknown',uuid4())]
    broker = TypedBroker(references)
    client.app.state.event_update_broker = broker
    headers = login(client,'admin')
    response = client.get('/api/v1/events/stream',headers={**headers,'Last-Event-ID':'0-9'})
    assert response.status_code==200
    assert ': heartbeat' in response.text and broker.received_cursor=='0-9'
    assert response.text.count('event: security-event')==1
    assert response.text.count('event: behavior-occurrence')==1
    payloads = [json.loads(line.removeprefix('data: ')) for line in response.text.splitlines() if line.startswith('data: ')]
    assert payloads[0]['event_id']==security['event_id'] and payloads[0]['revision']==1
    assert payloads[0]['hidden'] is False
    assert payloads[1]['occurrence_id']==behavior['occurrence_id']
    assert payloads[1]['person_track_ids']==behavior['person_track_ids']


def test_behavior_handling_notifies_after_commit_and_survives_publication_failure(client, session_factory):
    seed_contract_references(session_factory)
    first, second = behavior_start(), behavior_start(track=4)
    with session_factory.begin() as session:
        BehaviorIngestion().ingest(session,first)
        BehaviorIngestion().ingest(session,second)
    broker = TypedBroker()
    broker.failing = True
    client.app.state.event_update_broker = broker
    headers = login(client,'admin')
    endpoint = f"/api/v1/behavior-occurrences/{first['occurrence_id']}/handling"
    for _ in range(2):
        result = client.patch(endpoint,headers=headers,json={'handling_status':'resolved','note':'Checked'})
        assert result.status_code==200 and result.json()['handling_status']=='resolved'
    assert broker.published==[UUID(first['occurrence_id'])]*2
    with session_factory() as session:
        rows = {str(event.occurrence_id):event for event in session.scalars(select(BehaviorOccurrence))}
        assert rows[first['occurrence_id']].handling_status=='resolved'
        assert rows[second['occurrence_id']].handling_status=='new'
        assert session.scalar(select(func.count()).select_from(BehaviorHandlingTransition))==1
    assert client.patch(endpoint,headers=headers,json={'handling_status':'false_alarm'}).status_code==409


@pytest.mark.asyncio
async def test_behavior_consumer_retries_publication_after_commit_without_duplicate_row(session_factory,test_redis_url):
    seed_contract_references(session_factory)
    payload = behavior_start()
    redis = Redis.from_url(test_redis_url,decode_responses=True,protocol=2)
    class Notifier:
        calls = []
        failing = True

        async def publish_behavior(self, identifier):
            with session_factory() as session:
                assert session.scalar(select(BehaviorOccurrence)).occurrence_id==identifier
            self.calls.append(identifier)
            if self.failing:
                raise EventUpdatePublishError('private')
            return '1-0'
    notifier = Notifier()
    consumer = RedisBehaviorConsumer(redis,'ia4-behavior-'+uuid4().hex,'ia4-tests','consumer',session_factory,notifier=notifier)
    try:
        await redis.xgroup_create(consumer.stream,consumer.group,id='0',mkstream=True)
        message_id = await redis.xadd(consumer.stream,{'payload':json.dumps(payload)})
        batches = await redis.xreadgroup(consumer.group,consumer.consumer,{consumer.stream:'>'},count=1)
        fields = batches[0][1][0][1]
        await consumer._accept(message_id,fields)
        assert (await redis.xpending(consumer.stream,consumer.group))['pending']==1
        notifier.failing = False
        await consumer._accept(message_id,fields)
        assert (await redis.xpending(consumer.stream,consumer.group))['pending']==0
        with session_factory() as session:
            assert session.scalar(select(func.count()).select_from(BehaviorOccurrence))==1
        assert notifier.calls==[UUID(payload['occurrence_id'])]*2
    finally:
        await redis.aclose()


@pytest.mark.asyncio
async def test_expired_behavior_publication_is_retained_for_retry(session_factory):
    seed_contract_references(session_factory)
    payload = behavior_start()
    with session_factory.begin() as session:
        BehaviorIngestion().ingest(session,payload)
        session.execute(update(BehaviorOccurrence).values(updated_at=datetime.now(UTC)-timedelta(minutes=5)))
    class Notifier:
        failing = True
        published = []

        async def publish_behavior(self, identifier):
            if self.failing:
                raise EventUpdatePublishError('private')
            self.published.append(identifier)
    notifier = Notifier()
    consumer = RedisBehaviorConsumer(None,'test','test','test',session_factory,notifier=notifier)
    await consumer._expire_stale()
    await consumer._flush_notifications()
    assert consumer._pending_notifications=={UUID(payload['occurrence_id'])}
    with session_factory() as session:
        event = session.scalar(select(BehaviorOccurrence))
        assert event.status=='ended' and event.details['end_reason']=='source_failed'
    notifier.failing = False
    await consumer._flush_notifications()
    assert not consumer._pending_notifications
    assert notifier.published==[UUID(payload['occurrence_id'])]
