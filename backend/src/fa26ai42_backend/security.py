from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

import jwt
from fastapi import HTTPException, status
from pydantic import BaseModel, ConfigDict
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from fa26ai42_backend.settings import Settings


Role = Literal["admin", "user"]
_PASSWORD_HASH = PasswordHash.recommended()
_AUTHENTICATION_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Thông tin xác thực không hợp lệ",
    headers={"WWW-Authenticate": "Bearer"},
)


class AccessTokenSubject(BaseModel):
    model_config = ConfigDict(extra="forbid")

    public_id: UUID
    username: str
    role: Role


class AccessTokenClaims(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sub: str
    username: str
    role: Role
    iss: str
    aud: str | list[str]
    iat: datetime
    nbf: datetime
    exp: datetime
    jti: str


def hash_password(password: str) -> str:
    if not 8 <= len(password) <= 1024:
        raise ValueError("Mật khẩu phải có từ 8 đến 1024 ký tự")
    return _PASSWORD_HASH.hash(password)


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        return _PASSWORD_HASH.verify(password, encoded_hash)
    except (TypeError, ValueError, UnknownHashError):
        return False


def create_access_token(
    subject: AccessTokenSubject,
    settings: Settings,
    *,
    now: datetime | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    issued_at = now or datetime.now(UTC)
    if issued_at.tzinfo is None:
        issued_at = issued_at.replace(tzinfo=UTC)
    lifetime = expires_delta or timedelta(minutes=settings.jwt_access_token_minutes)
    payload = {
        "sub": str(subject.public_id),
        "username": subject.username,
        "role": subject.role,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": issued_at,
        "nbf": issued_at,
        "exp": issued_at + lifetime,
        "jti": str(uuid4()),
    }
    return jwt.encode(
        payload,
        settings.jwt_secret.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str, settings: Settings) -> AccessTokenClaims:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={
                "require": ["sub", "username", "role", "iss", "aud", "iat", "nbf", "exp", "jti"]
            },
        )
        return AccessTokenClaims.model_validate(payload)
    except (jwt.PyJWTError, ValueError):
        raise _AUTHENTICATION_ERROR from None
