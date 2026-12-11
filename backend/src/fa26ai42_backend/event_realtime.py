from __future__ import annotations

from collections.abc import Iterator
from typing import Literal, Protocol
from uuid import UUID

from redis import Redis
from redis.asyncio import Redis as AsyncRedis
from redis.exceptions import RedisError


class EventUpdatePublishError(RuntimeError):
    pass


class EventUpdateReadError(RuntimeError):
    pass


SubjectType = Literal["security_event", "behavior_occurrence"]


def _field(fields: dict, name: str) -> str | None:
    value = fields.get(name) or fields.get(name.encode())
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            return None
    return value if isinstance(value, str) else None


class EventUpdateBroker(Protocol):
    def publish(self, event_id: UUID) -> str: ...

    def publish_behavior(self, occurrence_id: UUID) -> str: ...

    def iter_event_ids(self, cursor: str | None) -> Iterator[tuple[str | None, UUID | None]]: ...

    def iter_subjects(self, cursor: str | None) -> Iterator[tuple[str | None, SubjectType | None, UUID | None]]: ...


class AsyncEventUpdateNotifier(Protocol):
    async def publish(self, event_id: UUID) -> str: ...

    async def publish_behavior(self, occurrence_id: UUID) -> str: ...


class RedisEventUpdateBroker:
    def __init__(
        self, redis: Redis, stream: str, *, block_milliseconds: int, read_redis: Redis | None = None
    ) -> None:
        self._redis = redis
        self._read_redis = read_redis if read_redis is not None else redis
        self._stream = stream
        self._block_milliseconds = block_milliseconds

    def publish(self, event_id: UUID) -> str:
        try:
            message_id = self._redis.xadd(self._stream, {"event_id": str(event_id)})
        except RedisError as exc:
            raise EventUpdatePublishError("Không thể phát cập nhật sự kiện") from exc
        return message_id.decode() if isinstance(message_id, bytes) else str(message_id)

    def publish_behavior(self, occurrence_id: UUID) -> str:
        try:
            message_id = self._redis.xadd(self._stream, {
                "subject_type": "behavior_occurrence", "occurrence_id": str(occurrence_id),
            })
        except RedisError as exc:
            raise EventUpdatePublishError("Không thể phát cập nhật hành vi") from exc
        return message_id.decode() if isinstance(message_id, bytes) else str(message_id)

    def iter_event_ids(self, cursor: str | None) -> Iterator[tuple[str | None, UUID | None]]:
        # Preserve security-only subscribers while the shared stream gains behaviors.
        for reference, subject_type, identifier in self.iter_subjects(cursor):
            if identifier is None or subject_type == "security_event":
                yield reference, identifier

    def iter_subjects(self, cursor: str | None) -> Iterator[tuple[str | None, SubjectType | None, UUID | None]]:
        last_id = cursor or "$"
        while True:
            try:
                batches = self._read_redis.xread(
                    {self._stream: last_id},
                    count=100,
                    block=self._block_milliseconds,
                )
            except RedisError as exc:
                raise EventUpdateReadError("Không thể đọc cập nhật sự kiện") from exc
            if not batches:
                yield None, None, None
                continue
            for _stream_name, messages in batches:
                for message_id, fields in messages:
                    last_id = (
                        message_id.decode()
                        if isinstance(message_id, bytes)
                        else str(message_id)
                    )
                    # Old stream rows have only event_id and retain their meaning.
                    raw_type = _field(fields, "subject_type")
                    if ("subject_type" in fields or b"subject_type" in fields) and raw_type is None:
                        continue
                    subject_type = raw_type or ("security_event" if _field(fields, "event_id") else None)
                    if subject_type not in ("security_event", "behavior_occurrence"):
                        continue
                    raw_identifier = _field(fields, "event_id" if subject_type == "security_event" else "occurrence_id")
                    try:
                        identifier = UUID(str(raw_identifier))
                    except (TypeError, ValueError):
                        continue
                    yield last_id, subject_type, identifier


class RedisAsyncEventUpdateNotifier:
    def __init__(self, redis: AsyncRedis, stream: str) -> None:
        self._redis = redis
        self._stream = stream

    async def publish(self, event_id: UUID) -> str:
        try:
            message_id = await self._redis.xadd(
                self._stream, {"event_id": str(event_id)}
            )
        except RedisError as exc:
            raise EventUpdatePublishError("Không thể phát cập nhật sự kiện") from exc
        return message_id.decode() if isinstance(message_id, bytes) else str(message_id)

    async def publish_behavior(self, occurrence_id: UUID) -> str:
        try:
            message_id = await self._redis.xadd(self._stream, {
                "subject_type": "behavior_occurrence", "occurrence_id": str(occurrence_id),
            })
        except RedisError as exc:
            raise EventUpdatePublishError("Không thể phát cập nhật hành vi") from exc
        return message_id.decode() if isinstance(message_id, bytes) else str(message_id)
