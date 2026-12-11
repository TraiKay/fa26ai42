from base64 import b64decode
from importlib.resources import files
from pathlib import Path

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.alert_config import AlertPolicy, allowed_secret_ref
from fa26ai42_backend.alert_deliveries import DeliveryClaim, SendDelay, SendResult
from fa26ai42_backend.alert_transports import AlertMessage, send_gmail, send_telegram
from fa26ai42_backend.detection_configuration import format_roi_display_name
from fa26ai42_backend.live_frames import LiveFrameUnavailable, resolve_live_frame_image
from fa26ai42_backend.models import AlertChannel, BehaviorOccurrence, Camera, Event, EventTransition, Roi
from fa26ai42_backend.settings import Settings


MAX_JPEG_BYTES = 5 * 1024 * 1024
EVENT_LABELS = {
    "intrusion": "Xâm nhập",
    "restricted": "Vi phạm vùng cấm",
    "loitering": "Hiện diện quá lâu",
    "long_presence": "Hiện diện lâu",
    "person_near_moto": "Người ở gần xe",
    "gathering": "Tụ tập tại chỗ",
}
RESERVE_QUOTA = """
local key = KEYS[1]
local count = tonumber(redis.call('GET', key) or '0')
if count >= tonumber(ARGV[1]) then
    return math.max(1, redis.call('TTL', key))
end
if redis.call('INCR', key) == 1 then
    redis.call('EXPIRE', key, ARGV[2])
end
return 0
"""


def read_alert_snapshot(media_root: Path, relative_path: str | None) -> bytes | None:
    if relative_path is None:
        return None
    try:
        path = resolve_live_frame_image(media_root, relative_path)
        if not path.is_file():
            return None
        with path.open("rb") as stream:
            data = stream.read(MAX_JPEG_BYTES + 1)
    except (LiveFrameUnavailable, OSError, RuntimeError, ValueError):
        return None
    if len(data) > MAX_JPEG_BYTES or not data.startswith(b"\xff\xd8\xff") or not data.endswith(b"\xff\xd9"):
        return None
    return data


def sample_alert_message() -> AlertMessage:
    sample = files("fa26ai42_backend").joinpath("alert-test-sample.b64").read_bytes()
    return AlertMessage("FA26AI42 — Gửi thử kênh cảnh báo. Đây là dữ liệu mẫu.", b64decode(sample))


class AlertDispatcher:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        redis: Redis,
        settings: Settings,
        policy: AlertPolicy,
    ) -> None:
        self._sessions = sessions
        self._redis = redis
        self._settings = settings
        self._policy = policy

    def send(self, claim: DeliveryClaim, timeout: float) -> SendResult | SendDelay:
        try:
            with self._sessions() as session:
                channel = session.get(AlertChannel, claim.channel_id)
                if channel is None or not channel.enabled or not allowed_secret_ref(channel.channel_type, channel.secret_ref):
                    return SendResult.PERMANENT_FAILURE
                start = None
                behavior = None
                if claim.event_id is not None:
                    start = session.execute(
                        select(Camera.name, Roi.name, EventTransition.payload)
                        .select_from(Event)
                        .join(Camera, Camera.id == Event.camera_id)
                        .join(Roi, Roi.id == Event.roi_id)
                        .join(EventTransition, EventTransition.event_id == Event.id)
                        .where(Event.id == claim.event_id, EventTransition.lifecycle == "start")
                        .order_by(EventTransition.id)
                        .limit(1)
                    ).one_or_none()
                    if start is None:
                        return SendResult.PERMANENT_FAILURE
                elif claim.behavior_occurrence_id is not None:
                    behavior = session.execute(
                        select(BehaviorOccurrence, Camera.name, Roi.name).join(Camera, Camera.id == BehaviorOccurrence.camera_id)
                        .outerjoin(Roi, Roi.id == BehaviorOccurrence.roi_id).where(BehaviorOccurrence.id == claim.behavior_occurrence_id)
                    ).one_or_none()
                    if behavior is None:
                        return SendResult.PERMANENT_FAILURE

        except SQLAlchemyError:
            return SendResult.TEMPORARY_FAILURE

        origin = self._settings.dashboard_public_base_url
        if channel.channel_type != "dashboard" and (start is not None or behavior is not None) and not origin:
            return SendResult.CONFIGURATION_MISSING

        limits = getattr(self._policy.rate_limits, channel.channel_type)
        try:
            wait_seconds = int(self._redis.eval(
                RESERVE_QUOTA, 1, f"fa26ai42:alerts:quota:{channel.public_id}",
                limits.max_deliveries, limits.window_seconds,
            ))
        except RedisError:
            return SendResult.TEMPORARY_FAILURE
        if wait_seconds:
            return SendDelay(wait_seconds, attempted=False)
        if channel.channel_type == "dashboard":
            # The existing event consumer notifies the dashboard over SSE.
            return SendResult.SENT

        if behavior is not None:
            occurrence, camera_name, roi_name = behavior
            zone_label = format_roi_display_name(roi_name) or "Toàn khung"
            message = AlertMessage(
                text=(f"FA26AI42 — {EVENT_LABELS[occurrence.kind]}\nCamera: {camera_name}\n"
                      f"Vùng: {zone_label}\nMức độ: {occurrence.risk_level}\n"
                      f"Bắt đầu: {occurrence.started_at.isoformat()}\nMã lượt: {occurrence.occurrence_id}\n"
                      f"Chi tiết: {origin}/events?view=behaviors&occurrence={occurrence.occurrence_id}"),
                jpeg=read_alert_snapshot(self._settings.media_root, occurrence.snapshot_path),
            )
        elif start is None:
            message = sample_alert_message()
        else:
            camera_name, roi_name, payload = start
            zone_label = format_roi_display_name(roi_name) or "Toàn khung"
            message = AlertMessage(
                text=(
                    f"FA26AI42 — {EVENT_LABELS[payload['event_type']]}\n"
                    f"Camera: {' '.join(camera_name.split())}\n"
                    f"Vùng: {zone_label}\n"
                    f"Rủi ro: {payload['risk']['score']}/100 ({payload['risk']['level']})\n"
                    f"Bắt đầu: {payload['timestamps']['started_at']}\n"
                    f"Mã sự kiện: {payload['event_id']}\n"
                    f"Chi tiết: {origin}/events?event={payload['event_id']}"
                ),
                jpeg=read_alert_snapshot(self._settings.media_root, payload["media"]["snapshot_path"]),
            )
        settings = self._settings
        if channel.channel_type == "telegram":
            return send_telegram(settings.telegram_bot_token.get_secret_value(), settings.telegram_chat_id, message, timeout)
        return send_gmail(
            settings.gmail_smtp_user, settings.gmail_smtp_recipient,
            settings.gmail_smtp_app_password.get_secret_value(), message, timeout,
        )
