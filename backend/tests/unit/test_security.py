from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from fa26ai42_backend.security import (
    AccessTokenSubject,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from fa26ai42_backend.settings import Settings


def make_settings(secret: str = "s" * 48) -> Settings:
    return Settings(jwt_secret=secret)


def test_password_is_argon2_hashed_and_verifiable() -> None:
    encoded = hash_password("correct horse battery staple")

    assert encoded.startswith("$argon2")
    assert "correct horse battery staple" not in encoded
    assert verify_password("correct horse battery staple", encoded)
    assert not verify_password("wrong", encoded)


def test_access_token_round_trip_uses_expected_subject_and_role() -> None:
    subject = AccessTokenSubject(
        public_id=uuid4(),
        username="operator",
        role="user",
    )

    token = create_access_token(subject, make_settings())
    claims = decode_access_token(token, make_settings())

    assert claims.sub == str(subject.public_id)
    assert claims.username == "operator"
    assert claims.role == "user"


def test_access_token_rejects_wrong_secret_and_expired_token() -> None:
    subject = AccessTokenSubject(
        public_id=uuid4(),
        username="admin",
        role="admin",
    )
    token = create_access_token(subject, make_settings())

    with pytest.raises(HTTPException) as wrong_secret:
        decode_access_token(token, make_settings("z" * 48))
    assert wrong_secret.value.status_code == 401

    expired = create_access_token(
        subject,
        make_settings(),
        now=datetime.now(UTC) - timedelta(hours=2),
        expires_delta=timedelta(minutes=1),
    )
    with pytest.raises(HTTPException) as expired_error:
        decode_access_token(expired, make_settings())
    assert expired_error.value.status_code == 401
