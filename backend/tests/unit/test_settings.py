from __future__ import annotations

import pytest
from pydantic import ValidationError

from fa26ai42_backend.settings import Settings


def test_settings_build_service_urls_without_exposing_passwords() -> None:
    settings = Settings(
        database_host="db.internal",
        database_port=5433,
        database_name="fa26ai42_test",
        database_user="backend",
        database_password="db-secret",
        redis_host="cache.internal",
        redis_port=6380,
        redis_password="redis-secret",
        jwt_secret="x" * 48,
    )

    assert settings.database_url == (
        "postgresql+psycopg://backend:db-secret@db.internal:5433/fa26ai42_test"
    )
    assert settings.redis_url == "redis://:redis-secret@cache.internal:6380/0"
    assert "db-secret" not in repr(settings)
    assert "redis-secret" not in repr(settings)
    assert "x" * 48 not in repr(settings)


def test_settings_reject_short_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(jwt_secret="too-short")


def test_alert_settings_read_only_named_environment_values_and_hide_them(monkeypatch) -> None:
    values = {
        "TELEGRAM_BOT_TOKEN": "42:dummy-example",
        "TELEGRAM_CHAT_ID": "-98765",
        "GMAIL_SMTP_USER": "sender@example.test",
        "GMAIL_SMTP_APP_PASSWORD": "dummy-app-password",
        "GMAIL_SMTP_RECIPIENT": "receiver@example.test",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    settings = Settings(_env_file=None, jwt_secret="x" * 48)
    assert settings.telegram_bot_token.get_secret_value() == values["TELEGRAM_BOT_TOKEN"]
    assert settings.gmail_smtp_app_password.get_secret_value() == values["GMAIL_SMTP_APP_PASSWORD"]
    assert settings.telegram_chat_id == values["TELEGRAM_CHAT_ID"]
    assert settings.gmail_smtp_user == values["GMAIL_SMTP_USER"]
    assert settings.gmail_smtp_recipient == values["GMAIL_SMTP_RECIPIENT"]
    assert all(value not in repr(settings) for value in values.values())


def test_settings_validate_redis_reconnect_bounds(monkeypatch) -> None:
    monkeypatch.setenv("REDIS_RECONNECT_INITIAL_SECONDS", "5")
    monkeypatch.setenv("REDIS_RECONNECT_MAX_SECONDS", "2")
    with pytest.raises(ValidationError, match="redis_reconnect_max_seconds"):
        Settings(_env_file=None, jwt_secret="x" * 48)

