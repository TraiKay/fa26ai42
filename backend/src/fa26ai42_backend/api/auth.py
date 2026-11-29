from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from fa26ai42_backend.api.dependencies import (
    CurrentUser,
    DatabaseSession,
    get_app_settings,
)
from fa26ai42_backend.models import User
from fa26ai42_backend.schemas import (
    CurrentUserResponse,
    ErrorResponse,
    LoginRequest,
    TokenResponse,
)
from fa26ai42_backend.security import (
    AccessTokenSubject,
    create_access_token,
    verify_password,
)
from fa26ai42_backend.settings import Settings


router = APIRouter(prefix="/auth", tags=["Xác thực"])


@router.post(
    "/token",
    response_model=TokenResponse,
    responses={401: {"model": ErrorResponse}},
)
def login(
    body: LoginRequest,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> TokenResponse:
    user = session.scalar(
        select(User).where(
            User.username == body.username,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    )
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tên đăng nhập hoặc mật khẩu không đúng",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(
        AccessTokenSubject(
            public_id=user.public_id,
            username=user.username,
            role=user.role,
        ),
        settings,
    )
    return TokenResponse(
        access_token=token,
        expires_in=settings.jwt_access_token_minutes * 60,
    )


@router.get("/me", response_model=CurrentUserResponse)
def read_current_user(current_user: CurrentUser) -> CurrentUserResponse:
    return CurrentUserResponse.model_validate(current_user)

