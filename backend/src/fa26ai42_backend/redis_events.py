from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import ResponseError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.event_realtime import (
    AsyncEventUpdateNotifier,
    EventUpdatePublishError,
)
from fa26ai42_backend.event_ingestion import EventIngestionService
from fa26ai42_backend.storage_service import HISTORY_RESET_CUTOFF_REDIS_KEY, payload_at_or_before_cutoff


@dataclass(frozen=True, slots=True)
class ConsumerBatchResult:
    read: int
    acknowledged: int
    failed: int


class RedisEventPublisher:
    def __init__(self, redis: Redis, stream: str) -> None:
        self._redis = redis
        self._stream = stream

    async def publish(self, payload: dict[str, Any]) -> str:
        message_id = await self._redis.xadd(
            self._stream,
            {"payload": json.dumps(payload, ensure_ascii=False, separators=(",", ":"))},
        )
        return message_id.decode() if isinstance(message_id, bytes) else str(message_id)


class RedisEventConsumer:
    def __init__(
        self,
        redis: Redis,
        *,
        stream: str,
        group: str,
        consumer_name: str,
        session_factory: sessionmaker[Session],
        ingestion: EventIngestionService,
        notifier: AsyncEventUpdateNotifier | None = None,
    ) -> None:
        self._redis = redis
        self._stream = stream
        self._group = group
        self._consumer_name = consumer_name
        self._session_factory = session_factory
        self._ingestion = ingestion
        self._notifier = notifier

    async def ensure_group(self) -> None:
        try:
            await self._redis.xgroup_create(
                self._stream,
                self._group,
                id="0",
                mkstream=True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def consume_once(self, *, block_ms: int = 1000, count: int = 20) -> ConsumerBatchResult:
        await self.ensure_group()
        cutoff_raw = None
        if hasattr(self._redis, "get"):
            cutoff_raw = await self._redis.get(HISTORY_RESET_CUTOFF_REDIS_KEY)
        batches = await self._redis.xreadgroup(
            self._group,
            self._consumer_name,
            {self._stream: ">"},
            count=count,
            block=block_ms,
        )
        read = acknowledged = failed = 0
        for _stream_name, messages in batches:
            for message_id, fields in messages:
                read += 1
                try:
                    raw_payload = fields.get("payload") or fields.get(b"payload")
                    if isinstance(raw_payload, bytes):
                        raw_payload = raw_payload.decode("utf-8")
                    if not isinstance(raw_payload, str):
                        raise ValueError("Redis message thiếu field payload")
                    payload = json.loads(raw_payload)
                    if not isinstance(payload, dict):
                        raise ValueError("Redis payload phải là JSON object")
                    if payload_at_or_before_cutoff(payload, cutoff_raw):
                        await self._redis.xack(self._stream, self._group, message_id)
                        acknowledged += 1
                        continue
                    with self._session_factory.begin() as session:
                        result = self._ingestion.ingest(session, payload)
                    if self._notifier is not None:
                        await self._notifier.publish(result.event_id)
                    await self._redis.xack(self._stream, self._group, message_id)
                    acknowledged += 1
                except (
                    ValueError,
                    TypeError,
                    json.JSONDecodeError,
                    SQLAlchemyError,
                    EventUpdatePublishError,
                ):
                    failed += 1
        return ConsumerBatchResult(read=read, acknowledged=acknowledged, failed=failed)
