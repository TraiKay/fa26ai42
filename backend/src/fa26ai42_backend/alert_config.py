from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


DEFAULT_ALERTS_PATH = Path(__file__).resolve().parents[3] / "config" / "alerts.yaml"
PositiveSeconds = Annotated[float, Field(gt=0)]
SECRET_REFS = {
    "dashboard": None,
    "telegram": "TELEGRAM_BOT_TOKEN",
    "email": "GMAIL_SMTP_APP_PASSWORD",
}


def allowed_secret_ref(channel_type: str, secret_ref: str | None) -> bool:
    return secret_ref in (None, SECRET_REFS[channel_type])


class RateLimit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    max_deliveries: Annotated[int, Field(gt=0)]
    window_seconds: Annotated[int, Field(gt=0)]


class ChannelRateLimits(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    dashboard: RateLimit
    telegram: RateLimit
    email: RateLimit


class AlertPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)

    schema_version: Literal["1.0.0"]
    timeout_seconds: PositiveSeconds
    lease_seconds: PositiveSeconds
    max_attempts: Annotated[int, Field(ge=1, le=32767)]
    retry_delays_seconds: tuple[PositiveSeconds, ...]
    rate_limits: ChannelRateLimits

    @model_validator(mode="after")
    def validate_schedule(self) -> Self:
        if self.lease_seconds <= self.timeout_seconds:
            raise ValueError("lease_seconds phải lớn hơn timeout_seconds")
        if len(self.retry_delays_seconds) != self.max_attempts - 1:
            raise ValueError("Cần một khoảng chờ giữa mỗi hai lần thử")
        return self


def load_alert_policy(path: Path = DEFAULT_ALERTS_PATH) -> AlertPolicy:
    return AlertPolicy.model_validate_json(path.read_bytes())
