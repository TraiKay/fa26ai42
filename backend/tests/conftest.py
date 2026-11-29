from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.main import create_app
from fa26ai42_backend.settings import Settings


TABLES = (
    "alert_deliveries",
    "behavior_handling_transitions",
    "behavior_occurrences",
    "event_handling_transitions",
    "event_transitions",
    "events",
    "config_revisions",
    "rois",
    "cameras",
    "alert_channels",
    "users",
)


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL chưa được cấu hình")
    return url


@pytest.fixture(scope="session")
def test_redis_url() -> str:
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("TEST_REDIS_URL chưa được cấu hình")
    return url


@pytest.fixture(scope="session")
def engine(test_database_url: str) -> Iterator[Engine]:
    database_engine = create_engine(test_database_url, pool_pre_ping=True)
    yield database_engine
    database_engine.dispose()


@pytest.fixture()
def session_factory(engine: Engine) -> Iterator[sessionmaker[Session]]:
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))
    yield factory
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))


@pytest.fixture()
def app_settings() -> Settings:
    return Settings(jwt_secret="test-jwt-secret-that-is-longer-than-32-bytes")


@pytest.fixture()
def client(
    app_settings: Settings,
    engine: Engine,
    session_factory: sessionmaker[Session],
) -> Iterator[TestClient]:
    app = create_app(settings=app_settings, engine=engine, session_factory=session_factory)
    with TestClient(app) as test_client:
        yield test_client

