import os
from pathlib import Path
from threading import Event
import time

from redis import Redis

from fa26ai42_backend.db import create_database_engine, create_session_factory
from fa26ai42_backend.redis_resilience import RedisReconnectPolicy, run_sync_with_redis_reconnect
from fa26ai42_backend.runtime_export import publish_runtime_snapshot
from fa26ai42_backend.settings import get_settings


def run(*, stop_event: Event | None = None) -> None:
    settings = get_settings()
    policy = RedisReconnectPolicy.from_settings(settings)
    engine = create_database_engine(settings)
    sessions = create_session_factory(engine)
    interval = float(os.environ["WORKER_CONFIG_POLL_SECONDS"])
    ttl = int(os.environ["WORKER_CONFIG_TTL_SECONDS"])
    if not 0 < interval < ttl:
        raise ValueError("WORKER_CONFIG_TTL_SECONDS must exceed the polling interval")

    def step(redis: Redis) -> None:
        with sessions() as session:
            publish_runtime_snapshot(session, redis, os.environ["WORKER_CONFIG_KEY"], ttl_seconds=ttl)
        Path(os.environ["HEARTBEAT_PATH"]).touch()
        if stop_event is not None:
            stop_event.wait(interval)
        else:
            time.sleep(interval)

    try:
        run_sync_with_redis_reconnect(
            lambda: Redis.from_url(settings.redis_url, socket_timeout=5, socket_connect_timeout=5),
            step,
            policy,
            stop_event=stop_event,
            worker_name="config-exporter",
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    run()
