from __future__ import annotations

import asyncio
import sys
import os
from pathlib import Path

from redis.asyncio import Redis

from fa26ai42_backend.db import create_database_engine, create_session_factory
from fa26ai42_backend.event_ingestion import EventIngestionService, default_event_schema_path
from fa26ai42_backend.event_realtime import RedisAsyncEventUpdateNotifier
from fa26ai42_backend.redis_behaviors import RedisBehaviorConsumer
from fa26ai42_backend.redis_events import RedisEventConsumer
from fa26ai42_backend.redis_resilience import RedisReconnectPolicy, run_async_with_redis_reconnect
from fa26ai42_backend.settings import get_settings


async def run() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    settings = get_settings()
    policy = RedisReconnectPolicy.from_settings(settings)
    engine = create_database_engine(settings)
    sessions = create_session_factory(engine)
    ingestion = EventIngestionService(default_event_schema_path())

    async def runner(redis: Redis) -> None:
        notifier = RedisAsyncEventUpdateNotifier(redis, settings.redis_dashboard_event_stream)
        consumer = RedisEventConsumer(
            redis,
            stream=settings.redis_event_stream,
            group=settings.redis_event_consumer_group,
            consumer_name=settings.redis_event_consumer_name,
            session_factory=sessions,
            ingestion=ingestion,
            notifier=notifier,
        )
        behavior_consumer = RedisBehaviorConsumer(
            redis,
            settings.redis_event_stream,
            settings.redis_event_consumer_group,
            settings.redis_event_consumer_name,
            sessions,
            notifier=notifier,
        )

        async def consume_events() -> None:
            while True:
                result = await consumer.consume_once(block_ms=5000, count=20)
                if os.environ.get("HEARTBEAT_PATH"):
                    Path(os.environ["HEARTBEAT_PATH"]).touch()
                if result.failed:
                    print(
                        f"Redis batch có {result.failed} message lỗi; message được giữ pending để xử lý lại."
                    )

        tasks = [asyncio.create_task(consume_events()), asyncio.create_task(behavior_consumer.run())]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    try:
        await run_async_with_redis_reconnect(
            lambda: Redis.from_url(
                settings.redis_url,
                decode_responses=True,
                protocol=2,
                socket_timeout=10,
                socket_connect_timeout=5,
            ),
            runner,
            policy,
            worker_name="event-consumer",
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
