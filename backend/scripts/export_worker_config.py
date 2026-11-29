import os
import time
from pathlib import Path

from redis import Redis

from fa26ai42_backend.db import create_database_engine, create_session_factory
from fa26ai42_backend.runtime_export import publish_runtime_snapshot
from fa26ai42_backend.settings import get_settings


def run() -> None:
    settings = get_settings()
    engine = create_database_engine(settings)
    sessions = create_session_factory(engine)
    interval = float(os.environ["WORKER_CONFIG_POLL_SECONDS"])
    ttl = int(os.environ["WORKER_CONFIG_TTL_SECONDS"])
    if not 0 < interval < ttl:
        raise ValueError("WORKER_CONFIG_TTL_SECONDS must exceed the polling interval")
    try:
        with Redis.from_url(settings.redis_url, socket_timeout=5, socket_connect_timeout=5) as redis:
            while True:
                with sessions() as session:
                    publish_runtime_snapshot(session, redis, os.environ["WORKER_CONFIG_KEY"], ttl_seconds=ttl)
                Path(os.environ["HEARTBEAT_PATH"]).touch()
                time.sleep(interval)
    except KeyboardInterrupt:
        pass
    finally:
        engine.dispose()


if __name__ == "__main__":
    run()
