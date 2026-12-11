from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.models import User
from fa26ai42_backend.security import hash_password


def create_account(
    factory: sessionmaker[Session],
    username: str,
    role: str,
) -> None:
    with factory.begin() as session:
        session.add(
            User(
                username=username,
                password_hash=hash_password("password-123"),
                role=role,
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


def seed_roles(
    client: TestClient,
    factory: sessionmaker[Session],
) -> tuple[dict[str, str], dict[str, str]]:
    create_account(factory, "admin", "admin")
    create_account(factory, "operator", "user")
    return login(client, "admin"), login(client, "operator")


def test_user_cannot_mutate_admin_resources_but_admin_can(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    admin_headers, user_headers = seed_roles(client, session_factory)
    camera_payload = {
        "name": "Cổng sau",
        "source_type": "rtsp",
        "source_uri": "rtsp://camera.internal:554/live",
        "secret_ref": "CAMERA_BACK_GATE_PASSWORD",
        "enabled": True,
    }

    forbidden = client.post(
        "/api/v1/cameras", json=camera_payload, headers=user_headers
    )
    created = client.post(
        "/api/v1/cameras", json=camera_payload, headers=admin_headers
    )

    assert forbidden.status_code == 403
    assert created.status_code == 201
    assert created.json()["name"] == "Cổng sau"
    assert "source_uri" not in created.json()


def test_admin_creates_user_camera_and_roi_then_user_can_read_them(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    admin_headers, user_headers = seed_roles(client, session_factory)

    account = client.post(
        "/api/v1/users",
        json={
            "username": "security.viewer",
            "password": "another-password-123",
            "role": "user",
            "is_active": True,
        },
        headers=admin_headers,
    )
    camera = client.post(
        "/api/v1/cameras",
        json={
            "name": "Sân trước",
            "source_type": "file",
            "source_uri": "samples/front-yard.mp4",
            "secret_ref": None,
            "enabled": True,
        },
        headers=admin_headers,
    )
    assert camera.status_code == 201
    camera_id = camera.json()["public_id"]
    roi = client.post(
        f"/api/v1/cameras/{camera_id}/rois",
        json={
            "name": "Khu vực cấm xe",
            "rule_type": "restricted",
            "polygon": [[10, 10], [620, 10], [620, 350], [10, 350]],
            "coordinate_space": {"width": 640, "height": 360, "mode": "pixel"},
            "groups_watched": [],
            "groups_forbidden": ["two_wheelers", "four_wheelers"],
            "rule_parameters": {},
            "enabled": True,
        },
        headers=admin_headers,
    )

    assert account.status_code == 201
    assert roi.status_code == 201
    assert client.get("/api/v1/cameras", headers=user_headers).status_code == 200
    listed_rois = client.get(
        f"/api/v1/cameras/{camera_id}/rois", headers=user_headers
    )
    assert listed_rois.status_code == 200
    assert listed_rois.json()[0]["name"] == "Khu vực cấm xe"


def test_management_validation_rejects_credentials_and_out_of_bounds_polygon(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    admin_headers, _ = seed_roles(client, session_factory)

    unsafe_camera = client.post(
        "/api/v1/cameras",
        json={
            "name": "Unsafe",
            "source_type": "rtsp",
            "source_uri": "rtsp://admin:secret@camera.internal/live",
            "enabled": True,
        },
        headers=admin_headers,
    )
    safe_camera = client.post(
        "/api/v1/cameras",
        json={
            "name": "Safe",
            "source_type": "file",
            "source_uri": "samples/safe.mp4",
            "enabled": True,
        },
        headers=admin_headers,
    )
    invalid_roi = client.post(
        f"/api/v1/cameras/{safe_camera.json()['public_id']}/rois",
        json={
            "name": "Outside",
            "rule_type": "intrusion",
            "polygon": [[0, 0], [700, 0], [0, 100]],
            "coordinate_space": {"width": 640, "height": 360, "mode": "pixel"},
            "groups_watched": ["people"],
            "groups_forbidden": [],
            "rule_parameters": {},
            "enabled": True,
        },
        headers=admin_headers,
    )

    assert unsafe_camera.status_code == 422
    assert invalid_roi.status_code == 422
