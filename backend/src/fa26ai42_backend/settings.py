from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-dependent settings; business rules live outside `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    database_host: str = "localhost"
    database_port: int = Field(default=5432, ge=1, le=65535)
    database_name: str = "fa26ai42"
    database_user: str = "fa26ai42"
    database_password: SecretStr = Field(default=SecretStr(""), repr=False)

    redis_host: str = "localhost"
    redis_port: int = Field(default=6379, ge=1, le=65535)
    redis_password: SecretStr = Field(default=SecretStr(""), repr=False)
    redis_database: int = Field(default=0, ge=0)
    redis_event_stream: str = "security-events-v1"
    redis_event_consumer_group: str = "fa26ai42-backend-v1"
    redis_event_consumer_name: str = "backend-1"
    redis_dashboard_event_stream: str = "dashboard-event-updates-v1"
    redis_live_frame_prefix: str = "live-frame-v1"
    sse_block_milliseconds: int = Field(default=15000, ge=100, le=60000)
    redis_reconnect_initial_seconds: float = Field(default=1.0, gt=0, le=300)
    redis_reconnect_max_seconds: float = Field(default=15.0, gt=0, le=600)
    redis_reconnect_backoff_multiplier: float = Field(default=2.0, ge=1.0, le=10.0)
    redis_reconnect_jitter_ratio: float = Field(default=0.2, ge=0.0, le=1.0)

    media_root: Path = Path("media")
    dashboard_public_base_url: str = ""
    telegram_bot_token: SecretStr = Field(default=SecretStr(""), repr=False)
    telegram_chat_id: str = Field(default="", repr=False)
    gmail_smtp_user: str = Field(default="", repr=False)
    gmail_smtp_app_password: SecretStr = Field(default=SecretStr(""), repr=False)
    gmail_smtp_recipient: str = Field(default="", repr=False)

    jwt_secret: SecretStr = Field(
        validation_alias="JWT_SECRET",
        min_length=32,
        repr=False,
    )
    jwt_access_token_minutes: int = Field(default=30, ge=1, le=1440)
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_issuer: str = "fa26ai42-backend"
    jwt_audience: str = "fa26ai42-dashboard"

    @field_validator("dashboard_public_base_url")
    @classmethod
    def validate_dashboard_origin(cls, value: str) -> str:
        if not value:
            return value
        if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value) or "\\" in value:
            raise ValueError("Dashboard URL phải là origin HTTP/HTTPS không chứa thông tin đăng nhập")
        try:
            parts = urlsplit(value)
            valid = (parts.scheme in ("http", "https") and parts.hostname and parts.port != 0
                     and parts.username is None and parts.password is None
                     and parts.path in ("", "/") and not parts.query and not parts.fragment
                     and "?" not in value and "#" not in value)
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("Dashboard URL phải là origin HTTP/HTTPS không chứa thông tin đăng nhập")
        return value.rstrip("/")

    @model_validator(mode="after")
    def validate_redis_reconnect_bounds(self) -> Settings:
        if self.redis_reconnect_max_seconds < self.redis_reconnect_initial_seconds:
            raise ValueError("redis_reconnect_max_seconds must be >= redis_reconnect_initial_seconds")
        return self

    @property
    def database_url(self) -> str:
        user = quote(self.database_user, safe="")
        password = self.database_password.get_secret_value()
        credentials = user
        if password:
            credentials += f":{quote(password, safe='')}"
        return (
            f"postgresql+psycopg://{credentials}@{self.database_host}:"
            f"{self.database_port}/{quote(self.database_name, safe='')}"
        )

    @property
    def redis_url(self) -> str:
        password = self.redis_password.get_secret_value()
        credentials = f":{quote(password, safe='')}@" if password else ""
        return (
            f"redis://{credentials}{self.redis_host}:{self.redis_port}/"
            f"{self.redis_database}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
