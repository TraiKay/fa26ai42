from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.event_ingestion import EventIngestionService
from fa26ai42_backend.event_realtime import (
    EventUpdatePublishError,
    EventUpdateReadError,
)
from sqlalchemy import update

from fa26ai42_backend.models import Event, User
from fa26ai42_backend.security import hash_password
from fa26ai42_backend.api import events as events_api
from tests.integration.test_event_ingestion import (
    CONTRACT_ROOT,
    read_example,
    seed_contract_references,
)


class FakeEventUpdateBroker:
    def __init__(self, event_ids: list[UUID] | None = None) -> None:
        self.event_ids = event_ids or []
        self.published: list[UUID] = []
        self.received_cursor: str | None = None

    def publish(self, event_id: UUID) -> str:
        self.published.append(event_id)
        return f"{len(self.published)}-0"

    def iter_event_ids(self, cursor: str | None):
        self.received_cursor = cursor
        for index, event_id in enumerate(self.event_ids, start=1):
            yield f"{index}-0", event_id


class FakeLiveFrameStore:
    def __init__(self, frame: dict[str, object] | None) -> None:
        self.frame = frame

    def get(self, _camera_id: UUID) -> dict[str, object] | None:
        return self.frame


class EdgeEventUpdateBroker(FakeEventUpdateBroker):
    def iter_event_ids(self, cursor: str | None):
        self.received_cursor = cursor
        yield None, None
        yield "1-0", uuid4()
        raise EventUpdateReadError("test failure")


class FailingEventUpdateBroker(FakeEventUpdateBroker):
    def publish(self, event_id: UUID) -> str:
        raise EventUpdatePublishError(str(event_id))


def create_operator(factory: sessionmaker[Session]) -> None:
    with factory.begin() as session:
        session.add(
            User(
                username="operator",
                password_hash=hash_password("password-123"),
                role="user",
                is_active=True,
            )
        )


def login(client: TestClient, username: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/token",
        json={"username": username, "password": "password-123"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def seed_event(factory: sessionmaker[Session]) -> dict[str, object]:
    seed_contract_references(factory)
    payload = read_example("event-start-v1.json")
    with factory.begin() as session:
        EventIngestionService(CONTRACT_ROOT / "event-schema-v1.json").ingest(
            session, payload
        )
    return payload


def test_snapshot_requires_login_and_returns_jpeg_to_both_roles(
    client: TestClient, session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    payload = seed_event(session_factory)
    create_operator(session_factory)
    url = f"/api/v1/events/{payload['event_id']}/snapshot"
    client.app.state.settings.media_root = tmp_path
    event_id = UUID(str(payload["event_id"]))
    with session_factory.begin() as session:
        session.execute(
            update(Event).where(Event.event_id == event_id).values(snapshot_path="evidence.jpg")
        )
    jpeg_bytes = b"\xff\xd8\xff\xd9"
    (tmp_path / "evidence.jpg").write_bytes(jpeg_bytes)
    assert client.get(url).status_code == 401
    for username in ("operator", "admin"):
        response = client.get(url, headers=login(client, username))
        assert response.status_code == 200
        assert response.content == jpeg_bytes
        assert response.headers["content-type"] == "image/jpeg"
        assert "no-store" in response.headers["cache-control"]
        assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("path", [None, "missing.jpeg", "../outside.jpg", "evidence.png"])
def test_unavailable_snapshot_returns_safe_404(
    client: TestClient, session_factory: sessionmaker[Session], tmp_path: Path, path: str | None
) -> None:
    payload = seed_event(session_factory)
    event_id = UUID(str(payload["event_id"]))
    client.app.state.settings.media_root = tmp_path / "media"
    (tmp_path / "outside.jpg").write_bytes(b"outside")
    with session_factory.begin() as session:
        session.execute(update(Event).where(Event.event_id == event_id).values(snapshot_path=path))
    headers = login(client, "admin")
    response = client.get(f"/api/v1/events/{event_id}/snapshot", headers=headers)
    unknown = client.get(f"/api/v1/events/{uuid4()}/snapshot", headers=headers)
    assert response.status_code == unknown.status_code == 404
    assert response.json() == unknown.json() == {"detail": "Không tìm thấy ảnh bằng chứng"}


def test_user_and_admin_handle_event_with_idempotent_audit(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    payload = seed_event(session_factory)
    create_operator(session_factory)
    user_headers = login(client, "operator")
    admin_headers = login(client, "admin")
    broker = FakeEventUpdateBroker()
    client.app.state.event_update_broker = broker
    event_id = payload["event_id"]

    acknowledged = client.patch(
        f"/api/v1/events/{event_id}/handling",
        json={"handling_status": "acknowledged", "note": "Đã kiểm tra camera."},
        headers=user_headers,
    )
    repeated = client.patch(
        f"/api/v1/events/{event_id}/handling",
        json={"handling_status": "acknowledged", "note": "Không tạo bản ghi mới."},
        headers=user_headers,
    )
    resolved = client.patch(
        f"/api/v1/events/{event_id}/handling",
        json={"handling_status": "resolved", "note": "Không còn nguy cơ."},
        headers=admin_headers,
    )
    invalid = client.patch(
        f"/api/v1/events/{event_id}/handling",
        json={"handling_status": "acknowledged"},
        headers=admin_headers,
    )
    audit = client.get(
        f"/api/v1/events/{event_id}/handling-transitions", headers=user_headers
    )

    assert acknowledged.status_code == 200
    assert acknowledged.json()["handling_status"] == "acknowledged"
    assert acknowledged.json()["handled_by_user_public_id"] is not None
    assert repeated.status_code == 200
    assert resolved.status_code == 200
    assert resolved.json()["handling_status"] == "resolved"
    assert invalid.status_code == 409
    assert audit.status_code == 200
    assert [item["to_status"] for item in audit.json()] == [
        "acknowledged",
        "resolved",
    ]
    assert len(broker.published) == 3


def test_event_handling_rejects_unauthenticated_missing_and_invalid_input(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    seed_contract_references(session_factory)
    headers = login(client, "admin")
    missing_id = uuid4()

    assert (
        client.patch(
            f"/api/v1/events/{missing_id}/handling",
            json={"handling_status": "resolved"},
        ).status_code
        == 401
    )
    assert (
        client.patch(
            f"/api/v1/events/{missing_id}/handling",
            json={"handling_status": "resolved"},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/events/{missing_id}/handling",
            json={"handling_status": "new"},
            headers=headers,
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/events/{missing_id}/handling",
            json={"handling_status": "resolved", "note": "x" * 2001},
            headers=headers,
        ).status_code
        == 422
    )


def test_event_stream_requires_auth_and_emits_current_event_response(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    payload = seed_event(session_factory)
    headers = login(client, "admin")
    broker = FakeEventUpdateBroker([UUID(str(payload["event_id"]))])
    client.app.state.event_update_broker = broker

    assert client.get("/api/v1/events/stream").status_code == 401
    response = client.get(
        "/api/v1/events/stream",
        headers={**headers, "Last-Event-ID": "9-0"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: security-event" in response.text
    assert f"id: 1-0" in response.text
    data_line = next(line for line in response.text.splitlines() if line.startswith("data: "))
    event = json.loads(data_line.removeprefix("data: "))
    assert event["event_id"] == payload["event_id"]
    assert event["handling_status"] == "new"
    assert broker.received_cursor == "9-0"


def test_event_stream_emits_heartbeat_skips_missing_and_hides_broker_failure(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    seed_event(session_factory)
    headers = login(client, "admin")
    client.app.state.event_update_broker = EdgeEventUpdateBroker()

    response = client.get("/api/v1/events/stream", headers=headers)

    assert response.status_code == 200
    assert ": heartbeat" in response.text
    assert "event: service-error" in response.text
    assert "test failure" not in response.text


def test_event_handling_reports_broker_failure_and_missing_audit(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    payload = seed_event(session_factory)
    headers = login(client, "admin")
    client.app.state.event_update_broker = FailingEventUpdateBroker()

    failure = client.patch(
        f"/api/v1/events/{payload['event_id']}/handling",
        json={"handling_status": "acknowledged"},
        headers=headers,
    )
    missing_audit = client.get(
        f"/api/v1/events/{uuid4()}/handling-transitions", headers=headers
    )

    assert failure.status_code == 503
    assert "test failure" not in failure.text
    assert missing_audit.status_code == 404


def test_event_handling_returns_not_found_if_projection_disappears(
    client: TestClient,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = seed_event(session_factory)
    headers = login(client, "admin")
    client.app.state.event_update_broker = FakeEventUpdateBroker()
    monkeypatch.setattr(events_api, "load_event_response", lambda *_args: None)

    response = client.patch(
        f"/api/v1/events/{payload['event_id']}/handling",
        json={"handling_status": "dismissed"},
        headers=headers,
    )

    assert response.status_code == 404


def live_frame(camera_id: str, image_path: str) -> dict[str, object]:
    frame = read_example("live-frame-v1.json")
    frame["camera_id"] = camera_id
    frame["image_path"] = image_path
    return frame


def test_live_frame_metadata_and_image_are_served_from_media_root(
    client: TestClient,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    payload = seed_event(session_factory)
    headers = login(client, "admin")
    camera_id = str(payload["camera_id"])
    relative_path = f"live/{camera_id}/latest.jpg"
    image = tmp_path / relative_path
    image.parent.mkdir(parents=True)
    image.write_bytes(b"\xff\xd8\xff\xd9")
    client.app.state.settings.media_root = tmp_path
    client.app.state.live_frame_store = FakeLiveFrameStore(
        live_frame(camera_id, relative_path)
    )

    metadata = client.get(
        f"/api/v1/cameras/{camera_id}/live-frame", headers=headers
    )
    image_response = client.get(
        f"/api/v1/cameras/{camera_id}/live-frame/image",
        params={"frame_sequence": 42},
        headers=headers,
    )

    assert metadata.status_code == 200
    assert metadata.json()["frame_sequence"] == 42
    assert image_response.status_code == 200
    assert image_response.headers["content-type"] == "image/jpeg"
    assert image_response.headers["cache-control"] == "no-store"
    assert image_response.content == b"\xff\xd8\xff\xd9"


def test_live_frame_handles_empty_stale_and_unsafe_metadata(
    client: TestClient,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    payload = seed_event(session_factory)
    headers = login(client, "admin")
    camera_id = str(payload["camera_id"])
    client.app.state.settings.media_root = tmp_path

    client.app.state.live_frame_store = FakeLiveFrameStore(None)
    assert (
        client.get(
            f"/api/v1/cameras/{camera_id}/live-frame", headers=headers
        ).status_code
        == 204
    )

    client.app.state.live_frame_store = FakeLiveFrameStore(
        live_frame(camera_id, f"live/{camera_id}/latest.jpg")
    )
    assert (
        client.get(
            f"/api/v1/cameras/{camera_id}/live-frame/image",
            params={"frame_sequence": 41},
            headers=headers,
        ).status_code
        == 404
    )

    client.app.state.live_frame_store = FakeLiveFrameStore(
        live_frame(camera_id, "../outside.jpg")
    )
    unsafe = client.get(
        f"/api/v1/cameras/{camera_id}/live-frame/image",
        params={"frame_sequence": 42},
        headers=headers,
    )
    assert unsafe.status_code == 503
    assert "outside" not in unsafe.text


def test_live_frame_rejects_missing_camera_unsupported_image_and_missing_file(
    client: TestClient,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    payload = seed_event(session_factory)
    headers = login(client, "admin")
    camera_id = str(payload["camera_id"])
    client.app.state.settings.media_root = tmp_path

    client.app.state.live_frame_store = FakeLiveFrameStore(
        live_frame(camera_id, f"live/{camera_id}/latest.png")
    )
    unsupported = client.get(
        f"/api/v1/cameras/{camera_id}/live-frame/image",
        params={"frame_sequence": 42},
        headers=headers,
    )

    client.app.state.live_frame_store = FakeLiveFrameStore(
        live_frame(camera_id, f"live/{camera_id}/missing.jpg")
    )
    missing_file = client.get(
        f"/api/v1/cameras/{camera_id}/live-frame/image",
        params={"frame_sequence": 42},
        headers=headers,
    )
    missing_camera = client.get(
        f"/api/v1/cameras/{uuid4()}/live-frame", headers=headers
    )

    assert unsupported.status_code == 503
    assert missing_file.status_code == 404
    assert missing_camera.status_code == 404

    # Missing image on disk makes metadata endpoints return 204 instead of stale 404,
    # while unsafe paths keep returning 503.
    assert client.get(f"/api/v1/cameras/{camera_id}/live-frame", headers=headers).status_code == 204
    client.app.state.live_frame_store = FakeLiveFrameStore(
        live_frame(camera_id, "../outside.jpg")
    )
    assert client.get(f"/api/v1/cameras/{camera_id}/live-frame", headers=headers).status_code == 503
    client.app.state.live_redis = SimpleNamespace(
        get=lambda _: json.dumps(
            {
                "schema_version": "2.0.0",
                "camera_id": camera_id,
                "camera_session_id": str(uuid4()),
                "frame_sequence": 1,
                "captured_at": "2026-11-04T00:00:00Z",
                "source": {"width": 640, "height": 360},
                "image_path": f"live-v2/{camera_id}/1.jpg",
                "objects": [],
                "behaviors": [],
            }
        )
    )
    assert client.get(f"/api/v1/cameras/{camera_id}/live-frame-v2", headers=headers).status_code == 204
