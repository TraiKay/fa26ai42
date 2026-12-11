from __future__ import annotations

import importlib
import json
from contextlib import contextmanager
from datetime import datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from redis.exceptions import ResponseError
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from fa26ai42_backend.api.config_revisions import create_revision
from fa26ai42_backend.api.dependencies import get_current_user
from fa26ai42_backend.db import (
    create_database_engine,
    create_session_factory,
    session_dependency,
)
from fa26ai42_backend.event_realtime import EventUpdatePublishError
from fa26ai42_backend.main import create_app
from fa26ai42_backend.models import User
from fa26ai42_backend.readiness import wait_until_ready
from fa26ai42_backend.redis_events import RedisEventConsumer, RedisEventPublisher
from fa26ai42_backend.schemas import (
    AlertChannelCreate,
    AlertChannelUpdate,
    CameraCreate,
    ConfigRevisionCreate,
    RoiCreate,
    UserCreate,
    reject_sensitive_keys,
)
from fa26ai42_backend.security import (
    AccessTokenSubject,
    create_access_token,
    hash_password,
    verify_password,
)
from fa26ai42_backend.settings import Settings, get_settings


def settings() -> Settings:
    return Settings(jwt_secret="test-secret-that-is-longer-than-thirty-two-bytes")


def test_schema_boundaries_reject_unsafe_management_values() -> None:
    invalid_factories = (
        lambda: UserCreate(
            username="bad name", password="password-123", role="user"
        ),
        lambda: CameraCreate(
            name="Camera",
            source_type="file",
            source_uri="samples/camera.mp4",
            secret_ref="lowercase-secret",
        ),
        lambda: CameraCreate(
            name="Camera", source_type="rtsp", source_uri="http://camera/live"
        ),
        lambda: CameraCreate(
            name="Camera", source_type="file", source_uri="/absolute/video.mp4"
        ),
        lambda: AlertChannelCreate(
            name="Telegram",
            channel_type="telegram",
            settings={},
            secret_ref="bad-secret-ref",
        ),
        lambda: ConfigRevisionCreate(
            scope="global",
            scope_public_id=uuid4(),
            config_version="1.0.0",
            config={"timing": {}},
        ),
        lambda: ConfigRevisionCreate(
            scope="global",
            scope_public_id=None,
            config_version="1.0.0",
            config={"unknown": {}},
        ),
        lambda: ConfigRevisionCreate(
            scope="global",
            scope_public_id=None,
            config_version="1.0.0",
            config={},
        ),
    )

    for factory in invalid_factories:
        with pytest.raises(ValidationError):
            factory()


def roi_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "ROI",
        "rule_type": "intrusion",
        "polygon": [(0, 0), (1, 0), (1, 1)],
        "coordinate_space": {"width": 1, "height": 1, "mode": "normalized"},
        "groups_watched": ["people"],
        "groups_forbidden": [],
        "rule_parameters": {},
    }
    payload.update(overrides)
    return payload


def test_roi_schema_covers_each_rule_invariant() -> None:
    invalid_payloads = (
        roi_payload(groups_watched=["people", "people"]),
        roi_payload(groups_watched=[], groups_forbidden=["four_wheelers"]),
        roi_payload(
            rule_type="restricted", groups_watched=[], groups_forbidden=[]
        ),
        roi_payload(
            rule_type="loitering",
            groups_watched=[],
            groups_forbidden=[],
            rule_parameters={"dwell_seconds": 5},
        ),
        roi_payload(
            rule_type="loitering",
            groups_watched=["people"],
            groups_forbidden=[],
            rule_parameters={"dwell_seconds": "five"},
        ),
        roi_payload(
            rule_type="loitering",
            groups_watched=["people"],
            groups_forbidden=[],
            rule_parameters={"dwell_seconds": 0},
        ),
    )
    for payload in invalid_payloads:
        with pytest.raises(ValidationError):
            RoiCreate.model_validate(payload)

    valid = RoiCreate.model_validate(
        roi_payload(
            rule_type="loitering",
            groups_watched=["people"],
            groups_forbidden=[],
            rule_parameters={"dwell_seconds": 5},
        )
    )
    assert valid.rule_type == "loitering"


def test_nested_secret_validation_and_optional_alert_settings() -> None:
    reject_sensitive_keys({"recipients": [{"address": "guard@example.test"}]})
    with pytest.raises(ValueError, match="api_token"):
        reject_sensitive_keys({"recipients": [{"api_token": "unsafe"}]})

    assert AlertChannelUpdate(settings=None).settings is None
    assert AlertChannelUpdate(settings={"subject": "Cảnh báo"}).settings == {
        "subject": "Cảnh báo"
    }


def test_security_boundaries_cover_invalid_hash_and_naive_time() -> None:
    with pytest.raises(ValueError, match="8 đến 1024"):
        hash_password("short")
    assert verify_password("password-123", "not-a-password-hash") is False

    subject = AccessTokenSubject(public_id=uuid4(), username="operator", role="user")
    token = create_access_token(subject, settings(), now=datetime(2026, 1, 1))
    assert isinstance(token, str)


def test_dependency_rejects_malformed_subject_and_missing_user() -> None:
    app_settings = settings()
    issued_at = datetime.now().astimezone()
    malformed = jwt.encode(
        {
            "sub": "not-a-uuid",
            "username": "operator",
            "role": "user",
            "iss": app_settings.jwt_issuer,
            "aud": app_settings.jwt_audience,
            "iat": issued_at,
            "nbf": issued_at,
            "exp": issued_at.replace(year=issued_at.year + 1),
            "jti": str(uuid4()),
        },
        app_settings.jwt_secret.get_secret_value(),
        algorithm=app_settings.jwt_algorithm,
    )
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=malformed)
    with pytest.raises(HTTPException) as malformed_error:
        get_current_user(credentials, SimpleNamespace(), app_settings)  # type: ignore[arg-type]
    assert malformed_error.value.status_code == 401

    missing_subject = AccessTokenSubject(
        public_id=uuid4(), username="missing", role="user"
    )
    missing_token = create_access_token(missing_subject, app_settings)
    missing_credentials = HTTPAuthorizationCredentials(
        scheme="Bearer", credentials=missing_token
    )

    class EmptySession:
        def scalar(self, _query: object) -> None:
            return None

    with pytest.raises(HTTPException) as missing_error:
        get_current_user(missing_credentials, EmptySession(), app_settings)  # type: ignore[arg-type]
    assert missing_error.value.status_code == 401


def test_settings_without_passwords_and_cached_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    no_passwords = settings()
    assert no_passwords.database_url == "postgresql+psycopg://fa26ai42@localhost:5432/fa26ai42"
    assert no_passwords.redis_url == "redis://localhost:6379/0"

    monkeypatch.setenv("JWT_SECRET", "environment-secret-that-is-longer-than-thirty-two")
    get_settings.cache_clear()
    try:
        assert get_settings().jwt_secret.get_secret_value().startswith("environment-secret")
    finally:
        get_settings.cache_clear()


def test_database_helpers_and_default_asgi_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    configured_engine = create_database_engine(settings())
    try:
        assert configured_engine.url.drivername == "postgresql+psycopg"
    finally:
        configured_engine.dispose()

    memory_engine = create_engine("sqlite+pysqlite:///:memory:")
    factory = create_session_factory(memory_engine)
    dependency = session_dependency(factory)
    session = next(dependency)
    assert session.bind is memory_engine
    with pytest.raises(StopIteration):
        next(dependency)
    memory_engine.dispose()

    monkeypatch.setenv("JWT_SECRET", "asgi-secret-that-is-longer-than-thirty-two-bytes")
    get_settings.cache_clear()
    module = importlib.import_module("fa26ai42_backend.asgi")
    assert module.app.title == "FA26AI42 Security API"
    module.app.state.engine.dispose()
    get_settings.cache_clear()


def test_health_security_headers_and_generic_error_response() -> None:
    memory_engine = create_engine("sqlite+pysqlite:///:memory:")
    app = create_app(
        settings=settings(),
        engine=memory_engine,
        session_factory=create_session_factory(memory_engine),
    )

    health_endpoint = next(route.endpoint for route in app.routes if route.path == "/health")
    health = health_endpoint()
    handler = app.exception_handlers[Exception]
    handler_call = handler(
        None, RuntimeError("internal detail must not leak")  # type: ignore[arg-type]
    )
    with pytest.raises(StopIteration) as completed:
        handler_call.send(None)  # type: ignore[union-attr]
    failure = completed.value.value

    assert health["status"] == "ok"
    assert "version" in health
    assert failure.status_code == 500
    assert json.loads(failure.body) == {"detail": "Đã xảy ra lỗi nội bộ"}
    memory_engine.dispose()


def test_readiness_rejects_negative_retry_configuration() -> None:
    with pytest.raises(ValueError, match="timeout_seconds"):
        wait_until_ready(lambda: None, service_name="test", timeout_seconds=-1)
    with pytest.raises(ValueError, match="interval_seconds"):
        wait_until_ready(lambda: None, service_name="test", interval_seconds=-1)


class FakeRedis:
    def __init__(self) -> None:
        self.acknowledged: list[object] = []

    async def xadd(self, _stream: str, _fields: dict[str, str]) -> bytes:
        return b"1-0"

    async def xgroup_create(self, *_args: object, **_kwargs: object) -> None:
        return None

    async def xreadgroup(self, *_args: object, **_kwargs: object) -> list[object]:
        return [
            (
                b"stream",
                [
                    (b"1-0", {b"payload": b'{"ok":true}'}),
                    (b"2-0", {}),
                    (b"3-0", {"payload": "[]"}),
                    (b"4-0", {"payload": '{"fail":true}'}),
                ],
            )
        ]

    async def xack(self, _stream: str, _group: str, message_id: object) -> None:
        self.acknowledged.append(message_id)


class FakeSessionFactory:
    @contextmanager
    def begin(self):  # type: ignore[no-untyped-def]
        yield object()


class SelectiveIngestion:
    def ingest(self, _session: object, payload: dict[str, object]) -> None:
        if payload.get("fail"):
            raise SQLAlchemyError("database failure")


def complete_immediate_coroutine(coroutine):  # type: ignore[no-untyped-def]
    with pytest.raises(StopIteration) as completed:
        coroutine.send(None)
    return completed.value.value


def test_redis_public_transport_handles_bytes_and_invalid_messages() -> None:
    redis = FakeRedis()
    publisher = RedisEventPublisher(redis, "events")  # type: ignore[arg-type]
    assert complete_immediate_coroutine(publisher.publish({"event": "ok"})) == "1-0"

    consumer = RedisEventConsumer(
        redis,  # type: ignore[arg-type]
        stream="events",
        group="backend",
        consumer_name="test",
        session_factory=FakeSessionFactory(),  # type: ignore[arg-type]
        ingestion=SelectiveIngestion(),  # type: ignore[arg-type]
    )
    result = complete_immediate_coroutine(consumer.consume_once(block_ms=0))

    assert result.read == 4
    assert result.acknowledged == 1
    assert result.failed == 3
    assert redis.acknowledged == [b"1-0"]


def test_redis_group_creation_propagates_unexpected_errors() -> None:
    class FailingRedis(FakeRedis):
        async def xgroup_create(self, *_args: object, **_kwargs: object) -> None:
            raise ResponseError("NOPERM")

    consumer = RedisEventConsumer(
        FailingRedis(),  # type: ignore[arg-type]
        stream="events",
        group="backend",
        consumer_name="test",
        session_factory=FakeSessionFactory(),  # type: ignore[arg-type]
        ingestion=SelectiveIngestion(),  # type: ignore[arg-type]
    )
    with pytest.raises(ResponseError, match="NOPERM"):
        consumer.ensure_group().send(None)


def test_redis_consumer_notifies_dashboard_and_keeps_failed_notification_pending() -> None:
    event_id = uuid4()

    class OneMessageRedis(FakeRedis):
        async def xreadgroup(self, *_args: object, **_kwargs: object) -> list[object]:
            return [(b"stream", [(b"1-0", {"payload": '{"ok":true}'})])]

    class IngestionWithResult:
        def ingest(self, _session: object, _payload: dict[str, object]) -> SimpleNamespace:
            return SimpleNamespace(event_id=event_id)

    class Notifier:
        def __init__(self, fail: bool = False) -> None:
            self.fail = fail
            self.event_ids: list[object] = []

        async def publish(self, published_event_id: object) -> str:
            self.event_ids.append(published_event_id)
            if self.fail:
                raise EventUpdatePublishError("notification failed")
            return "2-0"

    redis = OneMessageRedis()
    notifier = Notifier()
    consumer = RedisEventConsumer(
        redis,  # type: ignore[arg-type]
        stream="events",
        group="backend",
        consumer_name="test",
        session_factory=FakeSessionFactory(),  # type: ignore[arg-type]
        ingestion=IngestionWithResult(),  # type: ignore[arg-type]
        notifier=notifier,
    )
    success = complete_immediate_coroutine(consumer.consume_once(block_ms=0))

    failing_redis = OneMessageRedis()
    failing_notifier = Notifier(fail=True)
    failing_consumer = RedisEventConsumer(
        failing_redis,  # type: ignore[arg-type]
        stream="events",
        group="backend",
        consumer_name="test",
        session_factory=FakeSessionFactory(),  # type: ignore[arg-type]
        ingestion=IngestionWithResult(),  # type: ignore[arg-type]
        notifier=failing_notifier,
    )
    failure = complete_immediate_coroutine(failing_consumer.consume_once(block_ms=0))

    assert success.acknowledged == 1
    assert notifier.event_ids == [event_id]
    assert failure.failed == 1
    assert failing_redis.acknowledged == []


def test_config_revision_conflict_returns_public_409() -> None:
    class ConflictSession:
        def scalar(self, _query: object) -> None:
            return None

        def execute(self, _query: object) -> None:
            return None

        def add(self, _value: object) -> None:
            return None

        def commit(self) -> None:
            raise IntegrityError("insert", {}, RuntimeError("conflict"))

        def rollback(self) -> None:
            return None

    body = ConfigRevisionCreate(
        scope="global",
        scope_public_id=None,
        config_version="1.0.0",
        config={"timing": {"debounce_seconds": 1}},
    )
    admin = User(id=1, username="admin", password_hash="hash", role="admin")
    with pytest.raises(HTTPException) as error:
        create_revision(body, ConflictSession(), admin)  # type: ignore[arg-type]
    assert error.value.status_code == 409
