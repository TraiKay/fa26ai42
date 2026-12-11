from __future__ import annotations

from contextlib import closing
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.event_ingestion import EventIngestionService
from fa26ai42_backend.main import create_app
from fa26ai42_backend.redis_events import RedisEventConsumer, RedisEventPublisher
from fa26ai42_backend.settings import Settings
from tests.integration.test_event_ingestion import (
    CONTRACT_ROOT,
    read_example,
    seed_contract_references,
)


@pytest.mark.integration
def test_dashboard_stream_emits_heartbeat_when_idle_beyond_default_socket_timeout(
    test_redis_url: str, monkeypatch: pytest.MonkeyPatch, app_settings: Settings
) -> None:
    monkeypatch.setattr(Settings, "redis_url", property(lambda _: test_redis_url))
    settings = app_settings.model_copy(update={
        "redis_dashboard_event_stream": f"dashboard-heartbeat-test-{uuid4().hex}",
        "sse_block_milliseconds": 5500,
    })
    app = create_app(settings=settings)
    with TestClient(app), closing(app.state.event_update_broker.iter_event_ids(None)) as updates:
        assert next(updates) == (None, None)


@pytest.mark.integration
async def test_redis_stream_acknowledges_valid_event_and_leaves_invalid_pending(
    test_redis_url: str,
    session_factory: sessionmaker[Session],
) -> None:
    seed_contract_references(session_factory)
    suffix = uuid4().hex
    stream = f"security-events-test-{suffix}"
    group = f"backend-test-{suffix}"
    redis = Redis.from_url(test_redis_url, decode_responses=True, protocol=2)
    publisher = RedisEventPublisher(redis, stream)
    consumer = RedisEventConsumer(
        redis,
        stream=stream,
        group=group,
        consumer_name="pytest-consumer",
        session_factory=session_factory,
        ingestion=EventIngestionService(CONTRACT_ROOT / "event-schema-v1.json"),
    )
    try:
        await publisher.publish(read_example("event-start-v1.json"))
        valid = await consumer.consume_once(block_ms=10)
        valid_pending = await redis.xpending(stream, group)

        await publisher.publish({"not": "an event"})
        invalid = await consumer.consume_once(block_ms=10)
        invalid_pending = await redis.xpending(stream, group)
    finally:
        await redis.aclose()

    assert valid.read == 1
    assert valid.acknowledged == 1
    assert valid.failed == 0
    assert valid_pending["pending"] == 0
    assert invalid.read == 1
    assert invalid.acknowledged == 0
    assert invalid.failed == 1
    assert invalid_pending["pending"] == 1
