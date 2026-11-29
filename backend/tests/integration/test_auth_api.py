from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.models import User
from fa26ai42_backend.security import hash_password


def seed_user(
    factory: sessionmaker[Session],
    *,
    username: str,
    role: str,
    is_active: bool = True,
) -> User:
    with factory.begin() as session:
        user = User(
            username=username,
            password_hash=hash_password("password-123"),
            role=role,
            is_active=is_active,
        )
        session.add(user)
        session.flush()
        session.refresh(user)
        return user


def test_login_and_me_return_current_database_role(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    seeded = seed_user(session_factory, username="operator", role="user")

    login = client.post(
        "/api/v1/auth/token",
        json={"username": "OPERATOR", "password": "password-123"},
    )

    assert login.status_code == 200
    token = login.json()["access_token"]
    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me.status_code == 200
    assert me.json() == {
        "public_id": str(seeded.public_id),
        "username": "operator",
        "role": "user",
        "is_active": True,
    }


def test_login_uses_generic_error_and_inactive_user_cannot_login(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    seed_user(
        session_factory,
        username="disabled",
        role="user",
        is_active=False,
    )

    wrong_password = client.post(
        "/api/v1/auth/token",
        json={"username": "disabled", "password": "wrong-value"},
    )
    inactive = client.post(
        "/api/v1/auth/token",
        json={"username": "disabled", "password": "password-123"},
    )

    assert wrong_password.status_code == 401
    assert inactive.status_code == 401
    assert wrong_password.json() == inactive.json()


def test_me_requires_bearer_token(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
