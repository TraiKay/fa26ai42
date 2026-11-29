from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from fa26ai42_backend.api.dependencies import AdminUser, DatabaseSession
from fa26ai42_backend.models import User
from fa26ai42_backend.schemas import UserCreate, UserResponse, UserUpdate
from fa26ai42_backend.security import hash_password


router = APIRouter(prefix="/users", tags=["Tài khoản"])


def get_user_or_404(session: DatabaseSession, public_id: UUID) -> User:
    user = session.scalar(select(User).where(User.public_id == public_id))
    if user is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản")
    return user


@router.get("", response_model=list[UserResponse])
def list_users(session: DatabaseSession, admin: AdminUser) -> list[User]:
    del admin
    return list(session.scalars(select(User).order_by(User.id).limit(200)))


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, session: DatabaseSession, admin: AdminUser) -> User:
    del admin
    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        role=body.role,
        is_active=body.is_active,
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Tên đăng nhập đã tồn tại") from None
    session.refresh(user)
    return user


@router.patch("/{public_id}", response_model=UserResponse)
def update_user(
    public_id: UUID,
    body: UserUpdate,
    session: DatabaseSession,
    admin: AdminUser,
) -> User:
    user = get_user_or_404(session, public_id)
    if user.id == admin.id and body.is_active is False:
        raise HTTPException(status_code=409, detail="Admin không thể tự vô hiệu hóa")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    session.commit()
    session.refresh(user)
    return user


@router.delete("/{public_id}", status_code=status.HTTP_204_NO_CONTENT)
def soft_delete_user(
    public_id: UUID,
    session: DatabaseSession,
    admin: AdminUser,
) -> Response:
    user = get_user_or_404(session, public_id)
    if user.id == admin.id:
        raise HTTPException(status_code=409, detail="Admin không thể tự xóa")
    user.deleted_at = datetime.now(UTC)
    user.is_active = False
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
