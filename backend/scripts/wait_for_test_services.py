from __future__ import annotations

import os
import sys

from redis import Redis
from sqlalchemy import create_engine, text

from fa26ai42_backend.readiness import wait_until_ready


def required_environment(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise SystemExit(f"Thiếu {name}.")
    return value


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    database_url = required_environment("TEST_DATABASE_URL")
    redis_url = required_environment("TEST_REDIS_URL")
    database_engine = create_engine(database_url, pool_pre_ping=True, pool_size=1)
    redis_client = Redis.from_url(
        redis_url,
        decode_responses=True,
        protocol=2,
        socket_connect_timeout=1,
        socket_timeout=1,
    )

    def probe_postgresql() -> None:
        with database_engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    def probe_redis() -> None:
        if redis_client.ping() is not True:
            raise ConnectionError("Redis PING failed")

    try:
        wait_until_ready(probe_postgresql, service_name="PostgreSQL test")
        print("PostgreSQL test đã sẵn sàng.")
        wait_until_ready(probe_redis, service_name="Redis test")
        print("Redis test đã sẵn sàng.")
    finally:
        redis_client.close()
        database_engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
