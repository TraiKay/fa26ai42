from __future__ import annotations

import re
from datetime import datetime
from pathlib import PurePosixPath
from typing import Any, Literal
from uuid import UUID
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class LoginRequest(ApiModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=1024)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        return value.strip().lower()


class TokenResponse(ApiModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class CurrentUserResponse(ApiModel):
    public_id: UUID
    username: str
    role: Literal["admin", "user"]
    is_active: bool


class ErrorResponse(ApiModel):
    detail: str


Role = Literal["admin", "user"]
ObjectGroup = Literal["people", "two_wheelers", "four_wheelers"]
RuleType = Literal["intrusion", "restricted", "loitering"]
HandlingStatus = Literal["new", "acknowledged", "resolved", "dismissed", "false_alarm"]


def normalize_account_name(value: str) -> str:
    normalized = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,63}", normalized):
        raise ValueError("Tên đăng nhập chỉ dùng a-z, 0-9, dấu chấm, gạch dưới hoặc gạch ngang")
    return normalized


class UserCreate(ApiModel):
    username: str
    password: str = Field(min_length=8, max_length=1024)
    role: Role
    is_active: bool = True

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        return normalize_account_name(value)


class UserUpdate(ApiModel):
    role: Role | None = None
    is_active: bool | None = None


class UserResponse(ApiModel):
    public_id: UUID
    username: str
    role: Role
    is_active: bool
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class CameraCreate(ApiModel):
    name: str = Field(min_length=1, max_length=200)
    source_type: Literal["rtsp", "file"]
    source_uri: str = Field(min_length=1, max_length=2048)
    secret_ref: str | None = Field(default=None, max_length=200)
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()

    @field_validator("secret_ref")
    @classmethod
    def validate_secret_ref(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[A-Z][A-Z0-9_]*", value):
            raise ValueError("secret_ref phải là tên biến môi trường")
        return value

    @model_validator(mode="after")
    def validate_source(self) -> "CameraCreate":
        parsed = urlsplit(self.source_uri)
        if parsed.username or parsed.password:
            raise ValueError("source_uri không được chứa credential")
        if self.source_type == "rtsp":
            if parsed.scheme not in {"rtsp", "rtsps"} or not parsed.hostname:
                raise ValueError("Nguồn RTSP phải có URI rtsp:// hoặc rtsps:// hợp lệ")
        else:
            raw = self.source_uri.strip()
            if not raw or parsed.scheme or ":" in raw or raw.startswith(("/", "\\", "~")):
                raise ValueError("Nguồn file phải là đường dẫn tương đối")
            normalized = raw.replace("\\", "/")
            if ".." in PurePosixPath(normalized).parts:
                raise ValueError("Nguồn file phải là đường dẫn tương đối")
            self.source_uri = normalized
        return self


class CameraUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    source_type: Literal["rtsp", "file"] | None = None
    source_uri: str | None = Field(default=None, min_length=1, max_length=2048)
    secret_ref: str | None = Field(default=None, max_length=200)
    enabled: bool | None = None


class CameraResponse(ApiModel):
    public_id: UUID
    name: str
    source_type: Literal["rtsp", "file"]
    enabled: bool
    health_status: Literal["unknown", "online", "offline", "degraded"]
    last_seen_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CameraMediaSourceItem(ApiModel):
    relative_path: str
    size_bytes: int = Field(ge=0)
    directory: str


class CameraMediaSourcesResponse(ApiModel):
    media_root: str
    items: list[CameraMediaSourceItem]


class CoordinateSpace(ApiModel):
    width: float = Field(gt=0)
    height: float = Field(gt=0)
    mode: Literal["pixel", "normalized"]


class RoiCreate(ApiModel):
    name: str = Field(min_length=1, max_length=200)
    rule_type: RuleType
    polygon: list[tuple[float, float]] = Field(min_length=3)
    coordinate_space: CoordinateSpace
    groups_watched: list[ObjectGroup] = Field(default_factory=list)
    groups_forbidden: list[ObjectGroup] = Field(default_factory=list)
    rule_parameters: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def strip_roi_name(cls, value: str) -> str:
        stripped = value.strip()
        if stripped.startswith("__system__:"):
            raise ValueError("Tên ROI không được dùng tiền tố hệ thống __system__:")
        return stripped

    @field_validator("groups_watched", "groups_forbidden")
    @classmethod
    def groups_are_unique(cls, value: list[ObjectGroup]) -> list[ObjectGroup]:
        if len(value) != len(set(value)):
            raise ValueError("Danh sách nhóm không được trùng")
        return value

    @model_validator(mode="after")
    def validate_rule_and_polygon(self) -> "RoiCreate":
        maximum_x = 1.0 if self.coordinate_space.mode == "normalized" else self.coordinate_space.width
        maximum_y = 1.0 if self.coordinate_space.mode == "normalized" else self.coordinate_space.height
        if any(x < 0 or y < 0 or x > maximum_x or y > maximum_y for x, y in self.polygon):
            raise ValueError("Polygon nằm ngoài coordinate_space")
        if self.rule_type == "intrusion":
            if not self.groups_watched or self.groups_forbidden:
                raise ValueError("intrusion cần groups_watched và groups_forbidden rỗng")
        elif self.rule_type == "restricted":
            if not self.groups_forbidden:
                raise ValueError("restricted cần groups_forbidden")
        else:
            dwell = self.rule_parameters.get("dwell_seconds")
            if not self.groups_watched or not isinstance(dwell, (int, float)) or dwell <= 0:
                raise ValueError("loitering cần groups_watched và dwell_seconds > 0")
        return self


class RoiUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    rule_type: RuleType | None = None
    polygon: list[tuple[float, float]] | None = Field(default=None, min_length=3)
    coordinate_space: CoordinateSpace | None = None
    groups_watched: list[ObjectGroup] | None = None
    groups_forbidden: list[ObjectGroup] | None = None
    rule_parameters: dict[str, Any] | None = None
    enabled: bool | None = None


class RoiResponse(ApiModel):
    public_id: UUID
    camera_public_id: UUID
    name: str
    rule_type: RuleType
    polygon: list[tuple[float, float]]
    coordinate_space: CoordinateSpace
    groups_watched: list[ObjectGroup]
    groups_forbidden: list[ObjectGroup]
    rule_parameters: dict[str, Any]
    enabled: bool
    revision: int
    created_at: datetime
    updated_at: datetime


SENSITIVE_KEY_PARTS = ("password", "secret", "token", "credential", "api_key", "app_password")


def reject_sensitive_keys(value: Any, path: str = "settings") -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            lowered = str(key).lower()
            if any(part in lowered for part in SENSITIVE_KEY_PARTS):
                raise ValueError(f"{path}.{key} không được chứa bí mật")
            reject_sensitive_keys(nested, f"{path}.{key}")
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            reject_sensitive_keys(nested, f"{path}[{index}]")


class AlertChannelCreate(ApiModel):
    name: str = Field(min_length=1, max_length=200)
    channel_type: Literal["dashboard", "telegram", "email"]
    enabled: bool = True
    settings: dict[str, Any] = Field(default_factory=dict)
    secret_ref: str | None = Field(default=None, max_length=200)

    @field_validator("settings")
    @classmethod
    def no_secrets_in_settings(cls, value: dict[str, Any]) -> dict[str, Any]:
        reject_sensitive_keys(value)
        return value

    @field_validator("secret_ref")
    @classmethod
    def valid_secret_reference(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[A-Z][A-Z0-9_]*", value):
            raise ValueError("secret_ref phải là tên biến môi trường")
        return value


class AlertChannelUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    enabled: bool | None = None
    settings: dict[str, Any] | None = None
    secret_ref: str | None = Field(default=None, max_length=200)

    @field_validator("settings")
    @classmethod
    def no_secrets_in_settings(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is not None:
            reject_sensitive_keys(value)
        return value


class AlertChannelResponse(ApiModel):
    public_id: UUID
    name: str
    channel_type: Literal["dashboard", "telegram", "email"]
    enabled: bool
    settings: dict[str, Any]
    secret_ref: str | None
    created_at: datetime
    updated_at: datetime


class AlertDeliveryResponse(ApiModel):
    delivery_ref: UUID
    event_id: UUID | None
    occurrence_id: UUID | None = None
    subject_type: Literal["security_event", "behavior_occurrence", "test"] = "test"
    status: Literal["pending", "sending", "sent", "failed", "rate_limited", "uncertain"]
    attempt_count: int
    created_at: datetime
    next_attempt_at: datetime | None
    sent_at: datetime | None
    last_error_code: str | None


class AlertDeliveryPage(ApiModel):
    items: list[AlertDeliveryResponse]
    next_cursor: str | None


ALLOWED_CONFIG_ROOTS = {
    "detector",
    "tracker",
    "association",
    "video",
    "rules",
    "timing",
    "risk",
    "media",
}


class ConfigRevisionCreate(ApiModel):
    scope: Literal["global", "camera", "roi"]
    scope_public_id: UUID | None
    config_version: Literal["1.0.0", "1.1.0", "2.0.0", "2.1.0", "3.0.0", "3.1.0"]
    expected_revision: int | None = Field(default=None, ge=0, strict=True)
    config: dict[str, Any]

    @model_validator(mode="after")
    def validate_scope_and_config(self) -> "ConfigRevisionCreate":
        if (self.scope == "global") != (self.scope_public_id is None):
            raise ValueError("global không có scope_public_id; camera/roi bắt buộc có")
        accepted = ALLOWED_CONFIG_ROOTS | ({"grouping"} if self.config_version in ("2.0.0", "2.1.0", "3.0.0", "3.1.0") else set())
        extra_roots = set()
        if self.config_version in ("2.1.0", "3.0.0", "3.1.0"):
            extra_roots.add("behaviors")
        if self.config_version == "3.1.0":
            extra_roots.add("detection")
        unknown = set(self.config) - (accepted | extra_roots)
        if unknown or not self.config:
            raise ValueError("Config override rỗng hoặc chứa nhóm không được phép")
        reject_sensitive_keys(self.config, "config")
        if self.config_version in ("2.0.0", "2.1.0", "3.0.0", "3.1.0"):
            if self.expected_revision is None:
                raise ValueError("Config mới bắt buộc expected_revision")
        elif "risk" in self.config:
            raise ValueError("Chỉnh mức độ cần client config 2.0.0")
        from fa26ai42_backend.configuration import validate_override
        from fa26ai42_backend.behavior_configuration import validate_scope
        from fa26ai42_backend.detection_configuration import validate_detection_fragment
        if "behaviors" in self.config:
            validate_scope(self.config["behaviors"], self.scope)
        if "detection" in self.config:
            validate_detection_fragment(self.config["detection"], self.scope)
        validate_override(
            {key: value for key, value in self.config.items() if key not in ("behaviors", "detection")},
            self.scope,
            config_version=self.config_version,
        )
        return self


class ConfigRevisionResponse(ApiModel):
    scope: Literal["global", "camera", "roi"]
    scope_public_id: UUID | None
    revision: int
    config_version: str
    config: dict[str, Any]
    checksum: str
    is_active: bool
    created_by_user_public_id: UUID
    created_at: datetime


class ConfigEffectiveResponse(ApiModel):
    current_revision: int
    config_version: Literal["2.0.0", "3.0.0", "3.1.0"] = "2.0.0"
    active_override: dict[str, Any]
    effective_config: dict[str, Any]
    checksum: str


class EventResponse(ApiModel):
    event_id: UUID
    revision: int = Field(default=1, ge=1)
    hidden: bool = False
    schema_version: str
    camera_id: UUID
    roi_id: UUID
    canonical_track_id: str
    event_type: RuleType
    status: Literal["active", "ended"]
    handling_status: HandlingStatus
    handled_by_user_public_id: UUID | None
    handled_at: datetime | None
    handling_note: str | None
    object_class: Literal["moto", "truck", "bus", "person", "car"]
    object_group: ObjectGroup
    confidence: float
    bbox: dict[str, float]
    foot_point: dict[str, float]
    risk_score: int
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    dedup_key: str
    started_at: datetime
    last_observed_at: datetime
    ended_at: datetime | None
    snapshot_path: str | None
    clip_path: str | None
    metadata: dict[str, Any]


class EventTransitionResponse(ApiModel):
    lifecycle: Literal["start", "update", "end"]
    occurred_at: datetime
    payload: dict[str, Any]
    created_at: datetime


class EventHandlingUpdate(ApiModel):
    handling_status: Literal["acknowledged", "resolved", "dismissed", "false_alarm"]
    note: str | None = Field(default=None, max_length=2000)


class EventHandlingTransitionResponse(ApiModel):
    from_status: HandlingStatus
    to_status: Literal["acknowledged", "resolved", "dismissed", "false_alarm"]
    handled_by_user_public_id: UUID
    note: str | None
    occurred_at: datetime


class LiveFrameSource(ApiModel):
    width: int = Field(ge=1)
    height: int = Field(ge=1)


class LiveFrameObject(ApiModel):
    canonical_track_id: str = Field(min_length=1, max_length=128)
    class_id: int = Field(ge=0, le=4)
    class_name: Literal["moto", "truck", "bus", "person", "car"]
    group: ObjectGroup
    semantic_class: Literal["person_moto"] | None
    confidence: float = Field(ge=0, le=1)
    bbox: dict[str, float]
    foot_point: dict[str, float]

    @model_validator(mode="after")
    def validate_class_mapping(self) -> "LiveFrameObject":
        mapping = {
            0: ("moto", "two_wheelers"),
            1: ("truck", "four_wheelers"),
            2: ("bus", "four_wheelers"),
            3: ("person", "people"),
            4: ("car", "four_wheelers"),
        }
        if mapping[self.class_id] != (self.class_name, self.group):
            raise ValueError("class_id, class_name và group không khớp")
        required_bbox = {"x1", "y1", "x2", "y2"}
        if set(self.bbox) != required_bbox:
            raise ValueError("bbox phải có đúng x1, y1, x2, y2")
        if min(self.bbox.values()) < 0:
            raise ValueError("bbox không được có tọa độ âm")
        if self.bbox["x2"] < self.bbox["x1"] or self.bbox["y2"] < self.bbox["y1"]:
            raise ValueError("bbox không hợp lệ")
        if set(self.foot_point) != {"x", "y"} or min(self.foot_point.values()) < 0:
            raise ValueError("foot_point không hợp lệ")
        return self


class LiveFrameResponse(ApiModel):
    schema_version: Literal["1.0.0"]
    camera_id: UUID
    camera_session_id: UUID
    frame_sequence: int = Field(ge=0)
    captured_at: datetime
    source: LiveFrameSource
    image_path: str = Field(min_length=1, max_length=512)
    objects: list[LiveFrameObject] = Field(max_length=500)

    @field_validator("image_path")
    @classmethod
    def validate_image_path(cls, value: str) -> str:
        path = PurePosixPath(value)
        if (
            path.is_absolute()
            or "\\" in value
            or ":" in value
            or ".." in path.parts
            or value.startswith("~")
        ):
            raise ValueError("image_path phải là đường dẫn tương đối an toàn")
        return value

    @model_validator(mode="after")
    def validate_coordinate_space(self) -> "LiveFrameResponse":
        for tracked_object in self.objects:
            if (
                tracked_object.bbox["x2"] > self.source.width
                or tracked_object.bbox["y2"] > self.source.height
                or tracked_object.foot_point["x"] > self.source.width
                or tracked_object.foot_point["y"] > self.source.height
            ):
                raise ValueError("object nằm ngoài source dimensions")
        return self

