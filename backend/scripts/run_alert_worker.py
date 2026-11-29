from time import sleep
import os
from pathlib import Path

from redis import Redis

from fa26ai42_backend.alert_config import load_alert_policy
from fa26ai42_backend.alert_deliveries import DeliveryWorker
from fa26ai42_backend.alert_dispatch import AlertDispatcher
from fa26ai42_backend.db import create_database_engine, create_session_factory
from fa26ai42_backend.settings import get_settings


def run() -> None:
    settings = get_settings()
    policy = load_alert_policy()
    engine = create_database_engine(settings)
    sessions = create_session_factory(engine)
    try:
        with Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=policy.timeout_seconds,
            socket_timeout=policy.timeout_seconds,
        ) as redis:
            worker = DeliveryWorker(sessions, policy)
            dispatcher = AlertDispatcher(sessions, redis, settings, policy)
            while True:
                handled = worker.run_once(dispatcher.send)
                if os.environ.get("HEARTBEAT_PATH"):
                    Path(os.environ["HEARTBEAT_PATH"]).touch()
                if not handled:
                    sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        engine.dispose()


if __name__ == "__main__":
    run()
