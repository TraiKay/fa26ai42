import os
from pathlib import Path
from threading import Event
from time import sleep

from redis import Redis

from fa26ai42_backend.alert_config import load_alert_policy
from fa26ai42_backend.alert_deliveries import DeliveryWorker
from fa26ai42_backend.alert_dispatch import AlertDispatcher
from fa26ai42_backend.db import create_database_engine, create_session_factory
from fa26ai42_backend.redis_resilience import RedisReconnectPolicy, run_sync_with_redis_reconnect
from fa26ai42_backend.settings import get_settings


def run(*, stop_event: Event | None = None) -> None:
    settings = get_settings()
    reconnect_policy = RedisReconnectPolicy.from_settings(settings)
    policy = load_alert_policy()
    engine = create_database_engine(settings)
    sessions = create_session_factory(engine)
    worker = DeliveryWorker(sessions, policy)

    def step(redis: Redis) -> None:
        dispatcher = AlertDispatcher(sessions, redis, settings, policy)
        handled = worker.run_once(dispatcher.send)
        if os.environ.get("HEARTBEAT_PATH"):
            Path(os.environ["HEARTBEAT_PATH"]).touch()
        if not handled:
            if stop_event is not None:
                stop_event.wait(1)
            else:
                sleep(1)

    try:
        run_sync_with_redis_reconnect(
            lambda: Redis.from_url(
                settings.redis_url,
                socket_connect_timeout=policy.timeout_seconds,
                socket_timeout=policy.timeout_seconds,
            ),
            step,
            reconnect_policy,
            stop_event=stop_event,
            worker_name="alert-worker",
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    run()
