from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.alert_config import load_alert_policy
from fa26ai42_backend.alert_deliveries import DeliveryClaim, DeliveryWorker, SendDelay, SendResult
from fa26ai42_backend.alert_dispatch import AlertDispatcher

from fa26ai42_backend.event_ingestion import (
    EventContractError,
    EventIngestionService,
    EventReferenceError,
    default_event_schema_path,
    expected_risk_level,
    validate_relative_media_path,
)
from fa26ai42_backend.models import AlertChannel, AlertDelivery, Camera, Event, Roi, User
from fa26ai42_backend.security import hash_password
from fa26ai42_backend.settings import Settings


CONTRACT_ROOT = Path(__file__).resolve().parents[3] / "docs" / "contracts"


def read_example(name: str) -> dict[str, object]:
    return json.loads((CONTRACT_ROOT / "examples" / name).read_text(encoding="utf-8"))


def seed_contract_references(factory: sessionmaker[Session]) -> None:
    start = read_example("event-start-v1.json")
    with factory.begin() as session:
        admin = User(
            username="admin",
            password_hash=hash_password("password-123"),
            role="admin",
            is_active=True,
        )
        camera = Camera(
            public_id=UUID(str(start["camera_id"])),
            name="Cổng sau",
            source_type="file",
            source_uri="samples/back-gate.mp4",
            enabled=True,
        )
        session.add_all([admin, camera])
        session.flush()
        session.add(
            Roi(
                public_id=UUID(str(start["roi_id"])),
                camera_id=camera.id,
                name="Cổng sau",
                rule_type="intrusion",
                polygon=[[0, 0], [1920, 0], [1920, 1080], [0, 1080]],
                coordinate_space={"width": 1920, "height": 1080, "mode": "pixel"},
                groups_watched=["people", "two_wheelers"],
                groups_forbidden=[],
                rule_parameters={},
                enabled=True,
            )
        )


def admin_headers(client: TestClient) -> dict[str, str]:
    login = client.post(
        "/api/v1/auth/token",
        json={"username": "admin", "password": "password-123"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_first_start_enqueues_enabled_channels_in_the_event_transaction(
    session_factory: sessionmaker[Session],
) -> None:
    seed_contract_references(session_factory)
    start = read_example("event-start-v1.json")
    service = EventIngestionService(default_event_schema_path())
    with session_factory.begin() as session:
        session.add_all([
            AlertChannel(name="Dashboard", channel_type="dashboard"),
            AlertChannel(name="Telegram", channel_type="telegram"),
            AlertChannel(name="Email", channel_type="email", enabled=False),
        ])

    with session_factory() as session:
        service.ingest(session, start)
        event = session.scalar(select(Event))
        assert event is not None
        rows = session.execute(
            select(AlertDelivery.event_id, AlertChannel.name, AlertDelivery.status, AlertDelivery.attempt_count)
            .join(AlertChannel).order_by(AlertChannel.name)
        ).all()
        assert rows == [(event.id, "Dashboard", "pending", 0), (event.id, "Telegram", "pending", 0)]
        session.rollback()
        assert session.scalar(select(Event)) is None
        assert session.scalar(select(AlertDelivery)) is None

    with session_factory.begin() as session:
        service.ingest(session, start)
    with session_factory.begin() as session:
        session.add(AlertChannel(name="Kênh thêm sau", channel_type="dashboard"))
    with session_factory.begin() as session:
        assert not service.ingest(session, start).transition_created
        service.ingest(session, read_example("event-end-v1.json"))
        channels = session.scalars(select(AlertChannel.name).join(AlertDelivery).order_by(AlertChannel.name))
        assert channels.all() == ["Dashboard", "Telegram"]


@pytest.mark.parametrize("channel_type", ["dashboard", "telegram", "email"])
def test_alert_dispatch_uses_original_start_and_provider_settings(
    session_factory, test_redis_url, tmp_path, monkeypatch, channel_type,
):
    seed_contract_references(session_factory)
    service = EventIngestionService(default_event_schema_path())
    start = read_example("event-start-v1.json")
    original_path = tmp_path / start["media"]["snapshot_path"]
    original_path.parent.mkdir(parents=True)
    jpeg = b"\xff\xd8\xfftest\xff\xd9"
    original_path.write_bytes(jpeg)
    end = read_example("event-end-v1.json")
    end["media"]["snapshot_path"] = None
    with session_factory.begin() as session:
        session.add(AlertChannel(name="Kênh test", channel_type=channel_type))
        session.flush()
        service.ingest(session, start)
        service.ingest(session, end)

    settings = Settings(
        _env_file=None, jwt_secret="local-test-only-value-longer-than-32-bytes", media_root=tmp_path,
        telegram_bot_token="42:sample", telegram_chat_id="-123",
        gmail_smtp_user="sender@example.test", gmail_smtp_recipient="recipient@example.test",
        gmail_smtp_app_password="dummy-app-password",
        dashboard_public_base_url="http://127.0.0.1:60381",
    )
    telegram = Mock(return_value=SendResult.SENT)
    gmail = Mock(return_value=SendResult.SENT)
    monkeypatch.setattr("fa26ai42_backend.alert_dispatch.send_telegram", telegram)
    monkeypatch.setattr("fa26ai42_backend.alert_dispatch.send_gmail", gmail)
    policy = load_alert_policy()
    with Redis.from_url(test_redis_url) as redis:
        dispatcher = AlertDispatcher(session_factory, redis, settings, policy)
        assert DeliveryWorker(session_factory, policy).run_once(dispatcher.send)
    with session_factory() as session:
        assert session.scalar(select(AlertDelivery.status)) == "sent"
    if channel_type == "dashboard":
        telegram.assert_not_called()
        gmail.assert_not_called()
    elif channel_type == "telegram":
        token, chat, message, timeout = telegram.call_args.args
        assert (token, chat, timeout) == ("42:sample", "-123", policy.timeout_seconds)
        gmail.assert_not_called()
    else:
        sender, recipient, password, message, timeout = gmail.call_args.args
        assert (sender, recipient, password, timeout) == (
            "sender@example.test", "recipient@example.test", "dummy-app-password", policy.timeout_seconds,
        )
        telegram.assert_not_called()
    if channel_type != "dashboard":
        assert message.jpeg == jpeg and "70/100" in message.text
        assert start["event_id"] in message.text
        assert start["media"]["snapshot_path"] not in message.text


def test_dashboard_delivery_quota_is_shared_between_redis_clients(session_factory, test_redis_url, app_settings):
    seed_contract_references(session_factory)
    policy = load_alert_policy()
    policy = policy.model_copy(update={"rate_limits": policy.rate_limits.model_copy(update={
        "dashboard": policy.rate_limits.dashboard.model_copy(update={"max_deliveries": 1}),
    })})
    with session_factory.begin() as session:
        channel = AlertChannel(name="Dashboard", channel_type="dashboard")
        session.add(channel)
        session.flush()
        EventIngestionService(default_event_schema_path()).ingest(session, read_example("event-start-v1.json"))
        event_id = session.scalar(select(Event.id))
        claim = DeliveryClaim(1, event_id, channel.id, 1)
        quota_key = f"fa26ai42:alerts:quota:{channel.public_id}"
    with Redis.from_url(test_redis_url) as first_redis, Redis.from_url(test_redis_url) as second_redis:
        first = AlertDispatcher(session_factory, first_redis, app_settings, policy)
        second = AlertDispatcher(session_factory, second_redis, app_settings, policy)
        assert first.send(claim, 10) == SendResult.SENT
        delayed = second.send(claim, 10)
        assert isinstance(delayed, SendDelay)
        assert not delayed.attempted and 1 <= delayed.seconds <= policy.rate_limits.dashboard.window_seconds
        assert first_redis.get(quota_key) == b"1"
        assert first_redis.ttl(quota_key) > 0


@pytest.mark.parametrize("case", ["missing_channel", "disabled", "unknown_secret_ref", "missing_event"])
def test_dispatch_rejects_invalid_channel_or_event_before_reserving_quota(session_factory, app_settings, case):
    with session_factory.begin() as session:
        channel = AlertChannel(
            name="Telegram test", channel_type="telegram", enabled=case != "disabled",
            secret_ref="JWT_SECRET" if case == "unknown_secret_ref" else "TELEGRAM_BOT_TOKEN",
        )
        session.add(channel)
        session.flush()
        channel_id = -1 if case == "missing_channel" else channel.id
    redis = Mock()
    dispatcher = AlertDispatcher(session_factory, redis, app_settings, load_alert_policy())
    assert dispatcher.send(DeliveryClaim(1, -1, channel_id, 1), 10) == SendResult.PERMANENT_FAILURE
    redis.eval.assert_not_called()


@pytest.mark.parametrize("channel_type", ["dashboard", "telegram", "email"])
def test_dispatch_uses_synthetic_message_for_test_deliveries(
    session_factory, app_settings, test_redis_url, monkeypatch, channel_type,
):
    with session_factory.begin() as session:
        channel = AlertChannel(name="Kênh kiểm thử", channel_type=channel_type)
        session.add(channel)
        session.flush()
        session.add(AlertDelivery(channel_id=channel.id, status="pending"))
    telegram = Mock(return_value=SendResult.SENT)
    gmail = Mock(return_value=SendResult.SENT)
    monkeypatch.setattr("fa26ai42_backend.alert_dispatch.send_telegram", telegram)
    monkeypatch.setattr("fa26ai42_backend.alert_dispatch.send_gmail", gmail)
    policy = load_alert_policy()
    with Redis.from_url(test_redis_url) as redis:
        dispatcher = AlertDispatcher(session_factory, redis, app_settings, policy)
        assert DeliveryWorker(session_factory, policy).run_once(dispatcher.send)
    with session_factory() as session:
        delivery = session.scalar(select(AlertDelivery))
        assert delivery.status == "sent" and delivery.event_id is None
        assert session.scalar(select(Event)) is None
    if channel_type == "dashboard":
        telegram.assert_not_called()
        gmail.assert_not_called()
    else:
        sender = telegram if channel_type == "telegram" else gmail
        message = sender.call_args.args[-2]
        assert "dữ liệu mẫu" in message.text
        assert message.jpeg.startswith(b"\xff\xd8\xff") and message.jpeg.endswith(b"\xff\xd9")


def test_start_duplicate_and_end_are_stored_idempotently_and_read_through_api(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    seed_contract_references(session_factory)
    service = EventIngestionService(CONTRACT_ROOT / "event-schema-v1.json")
    start = read_example("event-start-v1.json")
    end = read_example("event-end-v1.json")

    with session_factory.begin() as session:
        first = service.ingest(session, start)
    with session_factory.begin() as session:
        duplicate = service.ingest(session, start)
    with session_factory.begin() as session:
        finished = service.ingest(session, end)

    headers = admin_headers(client)
    event = client.get(f"/api/v1/events/{start['event_id']}", headers=headers)
    timeline = client.get(
        f"/api/v1/events/{start['event_id']}/transitions", headers=headers
    )

    assert first.transition_created is True
    assert duplicate.transition_created is False
    assert finished.transition_created is True
    assert event.status_code == 200
    assert event.json()["status"] == "ended"
    assert event.json()["clip_path"].endswith("clip.mp4")
    assert [item["lifecycle"] for item in timeline.json()] == ["start", "end"]


def test_contract_business_validation_rejects_risk_mismatch_and_absolute_media(
    session_factory: sessionmaker[Session],
) -> None:
    seed_contract_references(session_factory)
    service = EventIngestionService(CONTRACT_ROOT / "event-schema-v1.json")
    bad_risk = read_example("event-start-v1.json")
    bad_risk["risk"]["level"] = "LOW"  # type: ignore[index]
    bad_media = read_example("event-start-v1.json")
    bad_media["media"]["snapshot_path"] = "C:\\secret\\snapshot.jpg"  # type: ignore[index]

    with session_factory() as session, pytest.raises(EventContractError, match="risk"):
        service.ingest(session, bad_risk)
    with session_factory() as session, pytest.raises(EventContractError, match="media"):
        service.ingest(session, bad_media)


def test_event_queries_cover_filters_and_missing_resources(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    seed_contract_references(session_factory)
    service = EventIngestionService(CONTRACT_ROOT / "event-schema-v1.json")
    start = read_example("event-start-v1.json")
    with session_factory.begin() as session:
        service.ingest(session, start)
    headers = admin_headers(client)

    filtered = client.get(
        "/api/v1/events",
        params={
            "status": "active",
            "event_type": start["event_type"],
            "risk_level": start["risk"]["level"],  # type: ignore[index]
            "camera_id": start["camera_id"],
        },
        headers=headers,
    )
    missing_id = uuid4()

    assert filtered.status_code == 200
    assert [item["event_id"] for item in filtered.json()] == [start["event_id"]]
    assert client.get(f"/api/v1/events/{missing_id}", headers=headers).status_code == 404
    assert (
        client.get(f"/api/v1/events/{missing_id}/transitions", headers=headers).status_code
        == 404
    )


def test_event_contract_rejects_each_cross_field_invariant(
    session_factory: sessionmaker[Session],
) -> None:
    seed_contract_references(session_factory)
    service = EventIngestionService(default_event_schema_path())

    invalid_schema = read_example("event-start-v1.json")
    invalid_schema.pop("object")
    with pytest.raises(EventContractError, match="schema"):
        service.validate(invalid_schema)

    cases: list[tuple[str, dict[str, object]]] = []
    bad_mapping = read_example("event-start-v1.json")
    bad_mapping["object"]["class_name"] = "car"  # type: ignore[index]
    cases.append(("class mapping", bad_mapping))
    bad_bbox = read_example("event-start-v1.json")
    bad_bbox["object"]["bbox"]["x2"] = 1  # type: ignore[index]
    cases.append(("bbox", bad_bbox))
    bad_dedup = read_example("event-start-v1.json")
    bad_dedup["dedup_key"] = "wrong"
    cases.append(("dedup_key", bad_dedup))
    bad_observed = read_example("event-start-v1.json")
    bad_observed["timestamps"]["last_observed_at"] = "2026-01-01T00:00:00Z"  # type: ignore[index]
    cases.append(("last_observed_at", bad_observed))
    bad_ended = read_example("event-end-v1.json")
    bad_ended["timestamps"]["ended_at"] = "2026-01-01T00:00:00Z"  # type: ignore[index]
    cases.append(("ended_at", bad_ended))

    for expected, payload in cases:
        with pytest.raises(EventContractError, match=expected):
            service.validate(payload)

    for unsafe in ("/absolute.jpg", "folder/../secret.jpg", "~/.secret"):
        with pytest.raises(EventContractError, match="media path"):
            validate_relative_media_path(unsafe)
    validate_relative_media_path(None)
    with pytest.raises(EventContractError, match="0-100"):
        expected_risk_level(101)


def test_ingestion_rejects_missing_reference_non_start_and_mutated_identity(
    session_factory: sessionmaker[Session],
) -> None:
    seed_contract_references(session_factory)
    service = EventIngestionService(CONTRACT_ROOT / "event-schema-v1.json")
    start = read_example("event-start-v1.json")

    missing_reference = read_example("event-start-v1.json")
    missing_reference["camera_id"] = str(uuid4())
    missing_reference["dedup_key"] = ":".join(
        (
            missing_reference["camera_id"],
            missing_reference["roi_id"],
            missing_reference["event_type"],
            missing_reference["canonical_track_id"],
        )
    )
    with session_factory() as session, pytest.raises(EventReferenceError):
        service.ingest(session, missing_reference)

    update_before_start = read_example("event-start-v1.json")
    update_before_start["event_id"] = str(uuid4())
    update_before_start["lifecycle"] = "update"
    with session_factory() as session, pytest.raises(EventContractError, match="bắt đầu"):
        service.ingest(session, update_before_start)

    with session_factory.begin() as session:
        service.ingest(session, start)
    mutated = read_example("event-start-v1.json")
    mutated["event_type"] = "restricted"
    mutated["dedup_key"] = ":".join(
        (
            mutated["camera_id"],
            mutated["roi_id"],
            mutated["event_type"],
            mutated["canonical_track_id"],
        )
    )
    with session_factory() as session, pytest.raises(EventContractError, match="bất biến"):
        service.ingest(session, mutated)
