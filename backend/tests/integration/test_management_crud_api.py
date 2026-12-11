from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from redis.exceptions import RedisError
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.models import User
from fa26ai42_backend.security import hash_password


def admin_headers(
    client: TestClient,
    factory: sessionmaker[Session],
) -> dict[str, str]:
    with factory.begin() as session:
        session.add(
            User(
                username="admin",
                password_hash=hash_password("password-123"),
                role="admin",
                is_active=True,
            )
        )
    response = client.post(
        "/api/v1/auth/token",
        json={"username": "admin", "password": "password-123"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def camera_payload(name: str = "Cổng chính") -> dict[str, object]:
    return {
        "name": name,
        "source_type": "file",
        "source_uri": "samples/main-gate.mp4",
        "secret_ref": None,
        "enabled": True,
    }


def roi_payload(name: str = "Lối đi bộ") -> dict[str, object]:
    return {
        "name": name,
        "rule_type": "restricted",
        "polygon": [[0, 0], [639, 0], [639, 359], [0, 359]],
        "coordinate_space": {"width": 640, "height": 360, "mode": "pixel"},
        "groups_watched": [],
        "groups_forbidden": ["four_wheelers"],
        "rule_parameters": {},
        "enabled": True,
    }


def test_user_crud_conflicts_and_missing_resources(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    headers = admin_headers(client, session_factory)
    created = client.post(
        "/api/v1/users",
        json={
            "username": "guard.one",
            "password": "guard-password-123",
            "role": "user",
            "is_active": True,
        },
        headers=headers,
    )
    assert created.status_code == 201
    public_id = created.json()["public_id"]

    assert client.get("/api/v1/users", headers=headers).status_code == 200
    duplicate = client.post(
        "/api/v1/users",
        json={
            "username": "guard.one",
            "password": "guard-password-123",
            "role": "user",
            "is_active": True,
        },
        headers=headers,
    )
    assert duplicate.status_code == 409

    updated = client.patch(
        f"/api/v1/users/{public_id}",
        json={"role": "admin", "is_active": True},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["role"] == "admin"

    current = client.get("/api/v1/auth/me", headers=headers).json()
    self_id = current["public_id"]
    assert (
        client.patch(
            f"/api/v1/users/{self_id}",
            json={"is_active": False},
            headers=headers,
        ).status_code
        == 409
    )
    assert client.delete(f"/api/v1/users/{self_id}", headers=headers).status_code == 409

    assert client.delete(f"/api/v1/users/{public_id}", headers=headers).status_code == 204
    missing = str(uuid4())
    assert (
        client.patch(
            f"/api/v1/users/{missing}", json={"role": "user"}, headers=headers
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/users/{missing}", headers=headers).status_code == 404


def test_camera_crud_conflicts_soft_delete_and_missing_resources(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    headers = admin_headers(client, session_factory)
    created = client.post("/api/v1/cameras", json=camera_payload(), headers=headers)
    assert created.status_code == 201
    public_id = created.json()["public_id"]

    assert client.get(f"/api/v1/cameras/{public_id}", headers=headers).status_code == 200
    assert (
        client.post("/api/v1/cameras", json=camera_payload(), headers=headers).status_code
        == 409
    )
    updated = client.patch(
        f"/api/v1/cameras/{public_id}",
        json={
            "name": "Cổng phụ",
            "source_type": "rtsp",
            "source_uri": "rtsp://camera.internal/live",
            "secret_ref": "CAMERA_PASSWORD",
            "enabled": False,
        },
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Cổng phụ"

    assert client.delete(f"/api/v1/cameras/{public_id}", headers=headers).status_code == 204
    assert client.get(f"/api/v1/cameras/{public_id}", headers=headers).status_code == 404
    missing = str(uuid4())
    assert (
        client.patch(
            f"/api/v1/cameras/{missing}", json={"enabled": False}, headers=headers
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/cameras/{missing}", headers=headers).status_code == 404


def test_roi_crud_conflicts_soft_delete_and_missing_resources(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    headers = admin_headers(client, session_factory)
    camera = client.post("/api/v1/cameras", json=camera_payload(), headers=headers)
    camera_id = camera.json()["public_id"]
    created = client.post(
        f"/api/v1/cameras/{camera_id}/rois", json=roi_payload(), headers=headers
    )
    assert created.status_code == 201
    public_id = created.json()["public_id"]

    assert (
        client.post(
            f"/api/v1/cameras/{camera_id}/rois", json=roi_payload(), headers=headers
        ).status_code
        == 409
    )
    updated = client.patch(
        f"/api/v1/rois/{public_id}",
        json={
            "name": "Sân chơi",
            "rule_type": "intrusion",
            "groups_watched": ["people"],
            "groups_forbidden": [],
            "enabled": False,
        },
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["revision"] == 2
    assert updated.json()["rule_type"] == "intrusion"

    assert client.delete(f"/api/v1/rois/{public_id}", headers=headers).status_code == 204
    missing = str(uuid4())
    assert (
        client.patch(
            f"/api/v1/rois/{missing}", json={"enabled": False}, headers=headers
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/rois/{missing}", headers=headers).status_code == 404


def test_alert_channel_crud_conflicts_disable_and_missing_resources(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    headers = admin_headers(client, session_factory)
    payload = {
        "name": "Bảng điều khiển",
        "channel_type": "dashboard",
        "enabled": True,
        "settings": {},
        "secret_ref": None,
    }
    created = client.post("/api/v1/alert-channels", json=payload, headers=headers)
    assert created.status_code == 201
    public_id = created.json()["public_id"]

    assert client.get("/api/v1/alert-channels", headers=headers).status_code == 200
    assert (
        client.post("/api/v1/alert-channels", json=payload, headers=headers).status_code
        == 409
    )
    updated = client.patch(
        f"/api/v1/alert-channels/{public_id}",
        json={"name": "Email bảo vệ", "enabled": False, "settings": {"subject": "Cảnh báo"}},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Email bảo vệ"
    assert client.delete(f"/api/v1/alert-channels/{public_id}", headers=headers).status_code == 204

    missing = str(uuid4())
    assert (
        client.patch(
            f"/api/v1/alert-channels/{missing}",
            json={"enabled": False},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/alert-channels/{missing}", headers=headers).status_code
        == 404
    )


def test_camera_lifecycle_and_source_changes_clear_stale_live_frames(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    headers = admin_headers(client, session_factory)
    created = client.post("/api/v1/cameras", json=camera_payload("Cam live"), headers=headers)
    assert created.status_code == 201
    camera_id = created.json()["public_id"]

    deleted_calls: list[tuple[str, ...]] = []

    class RecordingRedis:
        def __init__(self, fail: bool = False) -> None:
            self.fail = fail

        def get(self, _key: str) -> None:
            if self.fail:
                raise RedisError("temporary redis failure")
            return None

        def delete(self, *keys: str) -> int:
            if self.fail:
                raise RedisError("temporary redis failure")
            deleted_calls.append(keys)
            return len(keys)

    original_live_redis = client.app.state.live_redis
    client.app.state.live_redis = RecordingRedis()
    try:
        expected_keys = (f"live-frame-v1:{camera_id}", f"live-frame-v1-v2:{camera_id}")

        # Name-only edit keeps existing live frames intact.
        assert client.patch(
            f"/api/v1/cameras/{camera_id}", json={"name": "Cam đổi tên"}, headers=headers
        ).status_code == 200
        assert deleted_calls == []

        # Disabling, re-enabling, changing source, and soft-deleting clear stale keys.
        assert client.patch(
            f"/api/v1/cameras/{camera_id}", json={"enabled": False}, headers=headers
        ).status_code == 200
        assert client.patch(
            f"/api/v1/cameras/{camera_id}", json={"enabled": True}, headers=headers
        ).status_code == 200
        assert client.patch(
            f"/api/v1/cameras/{camera_id}",
            json={"source_type": "rtsp", "source_uri": "rtsp://camera.internal/live2"},
            headers=headers,
        ).status_code == 200
        assert client.delete(f"/api/v1/cameras/{camera_id}", headers=headers).status_code == 204
        assert deleted_calls == [expected_keys, expected_keys, expected_keys, expected_keys]

        # Redis errors during best-effort cleanup never fail camera mutations.
        created2 = client.post("/api/v1/cameras", json=camera_payload("Cam fallback"), headers=headers)
        assert created2.status_code == 201
        camera2_id = created2.json()["public_id"]
        client.app.state.live_redis = RecordingRedis(fail=True)
        assert client.patch(
            f"/api/v1/cameras/{camera2_id}", json={"enabled": False}, headers=headers
        ).status_code == 200
        client.app.state.live_redis = None
        assert client.delete(f"/api/v1/cameras/{camera2_id}", headers=headers).status_code == 204
    finally:
        client.app.state.live_redis = original_live_redis
