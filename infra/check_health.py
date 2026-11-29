import os
import sys
import time
from pathlib import Path
from urllib.request import urlopen

from redis import Redis


def check() -> None:
    mode = sys.argv[1]
    if mode == "heartbeat":
        age = time.time() - Path(os.environ["HEARTBEAT_PATH"]).stat().st_mtime
        if age > float(os.environ["HEARTBEAT_MAX_AGE_SECONDS"]):
            raise RuntimeError("Worker heartbeat expired")
        return
    from sqlalchemy import text
    from fa26ai42_backend.db import create_database_engine
    from fa26ai42_backend.settings import get_settings

    settings = get_settings()
    engine = create_database_engine(settings)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        with Redis.from_url(settings.redis_url, socket_timeout=3) as redis:
            redis.ping()
        with urlopen("http://127.0.0.1:8000/health", timeout=3) as response:
            if response.status != 200:
                raise RuntimeError("API health check failed")
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        check()
    except Exception:
        raise SystemExit(1) from None
