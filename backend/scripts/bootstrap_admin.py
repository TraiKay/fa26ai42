from __future__ import annotations

import os
import sys

from sqlalchemy import select

from fa26ai42_backend.db import create_database_engine, create_session_factory
from fa26ai42_backend.models import User
from fa26ai42_backend.schemas import normalize_account_name
from fa26ai42_backend.security import hash_password
from fa26ai42_backend.settings import get_settings


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    username = normalize_account_name(os.environ.get("BOOTSTRAP_ADMIN_USERNAME", "admin"))
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD")
    if not password:
        raise SystemExit("BOOTSTRAP_ADMIN_PASSWORD chưa được cấu hình")
    settings = get_settings()
    engine = create_database_engine(settings)
    factory = create_session_factory(engine)
    with factory.begin() as session:
        existing = session.scalar(
            select(User).where(User.username == username, User.deleted_at.is_(None))
        )
        if existing is not None:
            if existing.role == "admin" and existing.is_active:
                print(f"Admin '{username}' đã tồn tại; không thay đổi mật khẩu.")
                return 0
            raise SystemExit("Username bootstrap đã tồn tại nhưng không phải admin active")
        session.add(
            User(
                username=username,
                password_hash=hash_password(password),
                role="admin",
                is_active=True,
            )
        )
    print(f"Đã tạo admin '{username}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
