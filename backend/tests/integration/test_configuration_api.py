from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.models import AlertChannel, AlertDelivery, ConfigRevision, Event, User
from fa26ai42_backend.security import hash_password


def seed_role(factory: sessionmaker[Session], username: str, role: str) -> None:
    with factory.begin() as session:
        session.add(
            User(
                username=username,
                password_hash=hash_password("password-123"),
                role=role,
                is_active=True,
            )
        )


def token_headers(client: TestClient, username: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/token",
        json={"username": username, "password": "password-123"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_admin_queues_test_delivery_and_reads_history_without_an_ai_event(client, session_factory):
    seed_role(session_factory, "admin", "admin")
    seed_role(session_factory, "guard", "user")
    admin = token_headers(client, "admin")
    guard = token_headers(client, "guard")
    channel = client.post("/api/v1/alert-channels", json={
        "name": "Kênh thử", "channel_type": "dashboard",
    }, headers=admin).json()
    path = f"/api/v1/alert-channels/{channel['public_id']}"
    assert client.post(f"{path}/test-send", headers=guard).status_code == 403
    assert client.get(f"{path}/deliveries", headers=guard).status_code == 403
    first = client.post(f"{path}/test-send", headers=admin)
    second = client.post(f"{path}/test-send", headers=admin)
    assert first.status_code == second.status_code == 202
    assert first.json()["status"] == "pending"
    assert first.json()["event_id"] is None and second.json()["event_id"] is None
    assert first.json()["delivery_ref"] != second.json()["delivery_ref"]
    history = client.get(f"{path}/deliveries", params={"limit": 1}, headers=admin).json()
    assert history["items"] == [second.json()]
    older = client.get(f"{path}/deliveries", params={"limit": 1, "before": history["next_cursor"]}, headers=admin)
    assert older.json() == {"items": [first.json()], "next_cursor": None}
    with session_factory() as session:
        assert session.scalar(select(Event)) is None
        assert len(session.scalars(select(AlertDelivery)).all()) == 2


def test_test_send_checks_channel_state_and_allowed_provider_reference(client, session_factory):
    seed_role(session_factory, "admin", "admin")
    admin = token_headers(client, "admin")
    channels = "/api/v1/alert-channels"
    assert client.post(channels, json={
        "name": "Không hợp lệ", "channel_type": "telegram", "secret_ref": "JWT_SECRET",
    }, headers=admin).status_code == 422
    created = client.post(channels, json={
        "name": "Telegram thử", "channel_type": "telegram", "enabled": False,
    }, headers=admin)
    assert created.status_code == 201
    path = f"{channels}/{created.json()['public_id']}"
    assert client.post(f"{path}/test-send", headers=admin).status_code == 409
    assert client.patch(path, json={"secret_ref": "GMAIL_SMTP_APP_PASSWORD"}, headers=admin).status_code == 422
    assert client.patch(path, json={"enabled": True, "secret_ref": "TELEGRAM_BOT_TOKEN"}, headers=admin).status_code == 200
    assert client.get(f"{path}/deliveries", params={"before": "not-a-cursor"}, headers=admin).status_code == 422
    assert client.get(f"{path}/deliveries", params={"limit": 101}, headers=admin).status_code == 422
    assert client.get(f"{channels}/{uuid4()}/deliveries", headers=admin).status_code == 404
    with session_factory.begin() as session:
        channel = session.scalar(select(AlertChannel))
        session.add(AlertDelivery(channel_id=channel.id, status="failed", last_error_code="legacy sensitive detail"))
    history = client.get(f"{path}/deliveries", headers=admin)
    assert history.json()["items"][0]["last_error_code"] == "delivery_error"
    assert "legacy sensitive detail" not in history.text


def test_user_can_read_events_but_cannot_manage_config_or_alert_channels(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    seed_role(session_factory, "operator", "user")
    headers = token_headers(client, "operator")

    events = client.get("/api/v1/events", headers=headers)
    alert = client.post(
        "/api/v1/alert-channels",
        json={
            "name": "Dashboard",
            "channel_type": "dashboard",
            "enabled": True,
            "settings": {},
            "secret_ref": None,
        },
        headers=headers,
    )
    config = client.post(
        "/api/v1/config-revisions",
        json={
            "scope": "global",
            "scope_public_id": None,
            "config_version": "1.0.0",
            "config": {"timing": {"debounce_seconds": 1.5}},
        },
        headers=headers,
    )

    assert events.status_code == 200
    assert events.json() == []
    assert alert.status_code == 403
    assert config.status_code == 403


def test_admin_creates_safe_alert_channel_and_secret_value_is_rejected(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    seed_role(session_factory, "admin", "admin")
    headers = token_headers(client, "admin")

    created = client.post(
        "/api/v1/alert-channels",
        json={
            "name": "Security Telegram",
            "channel_type": "telegram",
            "enabled": True,
            "settings": {"parse_mode": "HTML"},
            "secret_ref": "TELEGRAM_BOT_TOKEN",
        },
        headers=headers,
    )
    unsafe = client.post(
        "/api/v1/alert-channels",
        json={
            "name": "Unsafe",
            "channel_type": "telegram",
            "enabled": True,
            "settings": {"bot_token": "real-secret-must-not-be-stored"},
            "secret_ref": None,
        },
        headers=headers,
    )

    assert created.status_code == 201
    assert created.json()["settings"] == {"parse_mode": "HTML"}
    assert unsafe.status_code == 422


@pytest.mark.parametrize("clock_adjustment", [None, "tie", "backwards"])
def test_config_revision_is_checksummed_and_only_latest_is_active(
    client: TestClient,
    session_factory: sessionmaker[Session],
    clock_adjustment: str | None,
) -> None:
    seed_role(session_factory, "admin", "admin")
    headers = token_headers(client, "admin")

    first = client.post(
        "/api/v1/config-revisions",
        json={
            "scope": "global",
            "scope_public_id": None,
            "config_version": "1.0.0",
            "config": {"timing": {"debounce_seconds": 1.0}},
        },
        headers=headers,
    )
    second = client.post(
        "/api/v1/config-revisions",
        json={
            "scope": "global",
            "scope_public_id": None,
            "config_version": "1.0.0",
            "config": {"timing": {"debounce_seconds": 2.0}},
        },
        headers=headers,
    )
    if clock_adjustment is not None:
        with session_factory.begin() as session:
            stored = session.scalars(select(ConfigRevision).order_by(ConfigRevision.revision)).all()
            stored[0].created_at = datetime(2026, 1, 1, tzinfo=UTC)
            stored[1].created_at = stored[0].created_at - timedelta(
                seconds=1 if clock_adjustment == "backwards" else 0
            )
    revisions = client.get("/api/v1/config-revisions", headers=headers)

    assert first.status_code == 201
    assert second.status_code == 201
    assert len(second.json()["checksum"]) == 64
    assert second.json()["revision"] == 2
    assert [item["revision"] for item in revisions.json()] == [2, 1]
    assert [item["is_active"] for item in revisions.json()] == [True, False]


def test_camera_and_roi_scoped_revisions_validate_their_targets(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    seed_role(session_factory, "admin", "admin")
    headers = token_headers(client, "admin")
    camera = client.post(
        "/api/v1/cameras",
        json={
            "name": "Cổng chính",
            "source_type": "file",
            "source_uri": "samples/main-gate.mp4",
            "enabled": True,
        },
        headers=headers,
    ).json()
    roi = client.post(
        f"/api/v1/cameras/{camera['public_id']}/rois",
        json={
            "name": "Sảnh",
            "rule_type": "intrusion",
            "polygon": [[0, 0], [640, 0], [640, 360], [0, 360]],
            "coordinate_space": {"width": 640, "height": 360, "mode": "pixel"},
            "groups_watched": ["people"],
            "groups_forbidden": [],
            "rule_parameters": {},
            "enabled": True,
        },
        headers=headers,
    ).json()

    camera_revision = client.post(
        "/api/v1/config-revisions",
        json={
            "scope": "camera",
            "scope_public_id": camera["public_id"],
            "config_version": "1.0.0",
            "config": {"video": {"reconnect_initial_delay_seconds": 12}},
        },
        headers=headers,
    )
    roi_revision = client.post(
        "/api/v1/config-revisions",
        json={
            "scope": "roi",
            "scope_public_id": roi["public_id"],
            "config_version": "1.1.0",
            "config": {"timing": {"debounce_seconds": 2}},
        },
        headers=headers,
    )
    missing_camera = client.post(
        "/api/v1/config-revisions",
        json={
            "scope": "camera",
            "scope_public_id": "00000000-0000-0000-0000-000000000001",
            "config_version": "1.0.0",
            "config": {"video": {"reconnect_initial_delay_seconds": 10}},
        },
        headers=headers,
    )
    missing_roi = client.post(
        "/api/v1/config-revisions",
        json={
            "scope": "roi",
            "scope_public_id": "00000000-0000-0000-0000-000000000002",
            "config_version": "1.0.0",
            "config": {"timing": {"debounce_seconds": 1}},
        },
        headers=headers,
    )

    assert camera_revision.status_code == 201
    assert roi_revision.status_code == 201
    assert camera_revision.json()["scope_public_id"] == camera["public_id"]
    assert roi_revision.json()["scope_public_id"] == roi["public_id"]
    assert missing_camera.status_code == 404
    assert missing_roi.status_code == 404
