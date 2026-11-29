from itertools import islice
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from redis.exceptions import RedisError

from fa26ai42_backend.event_realtime import (
    EventUpdatePublishError, EventUpdateReadError, RedisAsyncEventUpdateNotifier, RedisEventUpdateBroker,
)


def test_mixed_stream_keeps_security_legacy_references_and_behavior_subjects():
    event_id, occurrence_id = uuid4(), uuid4()
    redis = Mock()
    redis.xread.side_effect = [[], [('updates', [
        (b'2-0', {b'event_id':str(event_id).encode()}),
        ('3-0', {'subject_type':'behavior_occurrence', 'occurrence_id':str(occurrence_id)}),
        ('4-0', {'subject_type':'unknown', 'event_id':str(event_id)}),
        ('5-0', {'subject_type':b'\xff', 'event_id':str(event_id)}),
        ('6-0', {'subject_type':'behavior_occurrence', 'occurrence_id':b'\xff'}),
        ('6-1', {'event_id':123}),
        ('7-0', {'subject_type':'security_event', 'event_id':str(event_id)}),
    ])], RedisError('private')]
    broker = RedisEventUpdateBroker(redis,'updates',block_milliseconds=100)
    iterator = broker.iter_subjects('1-0')
    assert list(islice(iterator,4)) == [(None,None,None),('2-0','security_event',event_id),
                                     ('3-0','behavior_occurrence',occurrence_id),('7-0','security_event',event_id)]
    with pytest.raises(EventUpdateReadError):
        next(iterator)
    assert redis.xread.call_args.args[0] == {'updates':'7-0'}


def test_legacy_event_iterator_filters_behavior_and_behavior_publish_is_typed():
    event_id, occurrence_id = uuid4(), uuid4()
    redis = Mock()
    redis.xread.return_value = [('updates', [('1-0', {'subject_type':'behavior_occurrence','occurrence_id':str(occurrence_id)}),
                                             ('2-0', {'event_id':str(event_id)})])]
    redis.xadd.return_value = b'3-0'
    broker = RedisEventUpdateBroker(redis,'updates',block_milliseconds=100)
    assert next(broker.iter_event_ids(None)) == ('2-0',event_id)
    assert broker.publish_behavior(occurrence_id) == '3-0'
    redis.xadd.assert_called_with('updates',{'subject_type':'behavior_occurrence','occurrence_id':str(occurrence_id)})
    redis.xadd.side_effect = RedisError('private')
    with pytest.raises(EventUpdatePublishError):
        broker.publish_behavior(occurrence_id)


@pytest.mark.asyncio
@pytest.mark.parametrize('reference', ['1-0', b'1-0'])
async def test_async_behavior_publication_redacts_redis_error(reference):
    redis = AsyncMock()
    redis.xadd.return_value = reference
    notifier = RedisAsyncEventUpdateNotifier(redis,'updates')
    occurrence_id = uuid4()
    assert await notifier.publish_behavior(occurrence_id) == '1-0'
    redis.xadd.assert_called_with('updates',{'subject_type':'behavior_occurrence','occurrence_id':str(occurrence_id)})
    redis.xadd.side_effect = RedisError('private')
    with pytest.raises(EventUpdatePublishError):
        await notifier.publish_behavior(occurrence_id)


@pytest.mark.asyncio
async def test_behavior_consumer_retains_database_failure_and_rejects_bad_input():
    from sqlalchemy.exc import SQLAlchemyError
    from fa26ai42_backend.redis_behaviors import RedisBehaviorConsumer
    redis = AsyncMock()
    sessions = Mock()
    sessions.begin.side_effect = SQLAlchemyError('private')
    consumer = RedisBehaviorConsumer(redis,'events','group','consumer',sessions)
    await consumer._accept('1-0',{'payload':'{}'})
    redis.xack.assert_not_called()
    await consumer._expire_stale()
    for fields in ({'payload':'invalid JSON'}, {}, {'payload':None}):
        await consumer._accept('2-0',fields)
    assert redis.xack.await_count==redis.xadd.await_count==3
    consumer._pending_notifications.add(uuid4())
    await consumer._flush_notifications()
    assert not consumer._pending_notifications


@pytest.mark.asyncio
async def test_behavior_consumer_missing_start_stays_pending():
    from unittest.mock import MagicMock
    from fa26ai42_backend.behavior_ingestion import MissingBehaviorStart
    from fa26ai42_backend.redis_behaviors import RedisBehaviorConsumer
    redis = AsyncMock()
    sessions = MagicMock()
    consumer = RedisBehaviorConsumer(redis,'events','group','consumer',sessions)
    consumer.ingestion = Mock()
    consumer.ingestion.ingest.side_effect = MissingBehaviorStart('later')
    await consumer._accept('1-0',{'payload':'{}'})
    redis.xack.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize('existing_group', [False, True])
async def test_behavior_loop_notifies_expiry_and_processes_claimed_and_new_messages(existing_group):
    import asyncio
    from redis.exceptions import ResponseError
    from fa26ai42_backend.redis_behaviors import RedisBehaviorConsumer
    redis = AsyncMock()
    if existing_group:
        redis.xgroup_create.side_effect = ResponseError('BUSYGROUP Consumer Group already exists')
    redis.xautoclaim.return_value = ('1-0',[('claim',{'payload':'{}'})],[])
    redis.xreadgroup.side_effect = [[('stream',[('new',{'payload':'{}'})])],asyncio.CancelledError()]
    consumer = RedisBehaviorConsumer(redis,'events','group','consumer',Mock())
    consumer._accept = AsyncMock()
    consumer._expire_stale = AsyncMock()
    consumer._flush_notifications = AsyncMock()
    with pytest.raises(asyncio.CancelledError):
        await consumer.run()
    assert consumer._expire_stale.await_count==1
    assert consumer._flush_notifications.await_count==2
    assert consumer._accept.await_count==3
    assert consumer.claim_cursor=='1-0'


@pytest.mark.asyncio
async def test_behavior_group_creation_redis_error_is_not_masked():
    from redis.exceptions import ResponseError
    from fa26ai42_backend.redis_behaviors import RedisBehaviorConsumer
    redis = AsyncMock()
    redis.xgroup_create.side_effect = ResponseError('unavailable')
    with pytest.raises(ResponseError):
        await RedisBehaviorConsumer(redis,'events','group','consumer',Mock()).run()
