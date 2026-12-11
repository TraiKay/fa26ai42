"""Real AI engine JSON -> Redis -> backend DB using deterministic track inputs."""
import json
import os
from pathlib import Path
import subprocess
from uuid import uuid4

import pytest
from redis.asyncio import Redis
from sqlalchemy import func, select

from fa26ai42_backend.event_ingestion import EventIngestionService, default_event_schema_path
from fa26ai42_backend.models import AlertChannel, AlertDelivery, Event, EventTransition
from fa26ai42_backend.redis_events import RedisEventConsumer, RedisEventPublisher
from tests.integration.test_event_ingestion import read_example, seed_contract_references


@pytest.mark.asyncio
async def test_two_real_engine_tracks_roundtrip_redis_with_one_row_per_event(session_factory, test_redis_url):
    root = Path(__file__).resolve().parents[3]
    ai_root = root/'ai-worker'
    python = ai_root/('.venv/Scripts/python.exe' if os.name=='nt' else '.venv/bin/python')
    if not python.is_file():
        pytest.skip('AI venv is required for the cross-runtime smoke')
    example = read_example('event-start-v1.json')
    code = r'''
import json,sys,time
from dataclasses import replace
from uuid import uuid4
from app.config.events_config import load_events_config
from app.events.security_event_engine import SecurityEventEngine, EventFrame
from tests.unit.test_event_risk import observation
data=json.load(sys.stdin)
config=load_events_config('../config/events.yaml')
assert config.schema_version=='3.0.0'
assert config.timing.debounce_seconds==1
engine=SecurityEventEngine(config)
session=str(uuid4())
first=observation()
first=replace(first,zone=replace(first.zone,zone_id=data['roi_id']),canonical_track_id=session+':1')
second=replace(first,canonical_track_id=session+':2')
base=time.time()-60
payloads=[]
for offset,items in [(0,(first,)),(1,(first,)),(2,(first,second)),(3,(first,second)),(8,(first,second)),(10,())]:
    payloads.extend(row.payload for row in engine.process_frame(EventFrame(data['camera_id'],base+offset,items)))
print(json.dumps(payloads))
'''
    result = subprocess.run([str(python),'-c',code],cwd=ai_root, input=json.dumps(example),
                            capture_output=True,text=True,timeout=30)
    assert result.returncode==0, result.stderr
    payloads = json.loads(result.stdout)
    assert [item['lifecycle'] for item in payloads].count('start')==2
    seed_contract_references(session_factory)
    with session_factory.begin() as session:
        session.add(AlertChannel(name='IA3 dashboard queue only',channel_type='dashboard',enabled=True))
    redis = Redis.from_url(test_redis_url)
    stream = 'ia3-smoke-'+uuid4().hex
    try:
        publisher = RedisEventPublisher(redis,stream)
        for payload in payloads:
            await publisher.publish(payload)
            await publisher.publish(payload)
        consumer = RedisEventConsumer(redis,stream=stream,group='ia3-isolated',consumer_name='ia3-smoke',
            session_factory=session_factory,ingestion=EventIngestionService(default_event_schema_path()))
        batch = await consumer.consume_once(block_ms=1,count=100)
        assert batch.read==batch.acknowledged==2*len(payloads) and batch.failed==0
        with session_factory() as session:
            events = session.scalars(select(Event).order_by(Event.started_at)).all()
            assert len(events)==2 and all(event.group_id is None and event.status=='ended' for event in events)
            assert 0 < (events[1].started_at-events[0].started_at).total_seconds() < 10
            assert {event.canonical_track_id.rsplit(':',1)[1] for event in events}=={'1','2'}
            assert session.scalar(select(func.count()).select_from(EventTransition))==len(payloads)
            assert session.scalar(select(func.count()).select_from(AlertDelivery))==2
    finally:
        await redis.aclose()
