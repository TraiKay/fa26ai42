import asyncio
import json
import logging
from time import monotonic
from uuid import UUID

from redis.exceptions import ResponseError
from sqlalchemy.exc import SQLAlchemyError

from fa26ai42_backend.behavior_ingestion import BehaviorIngestion, MissingBehaviorStart, expire_stale_behaviors
from fa26ai42_backend.event_realtime import AsyncEventUpdateNotifier, EventUpdatePublishError
from fa26ai42_backend.models import BehaviorOccurrence
from fa26ai42_backend.storage_service import HISTORY_RESET_CUTOFF_REDIS_KEY, payload_at_or_before_cutoff

logger = logging.getLogger(__name__)


class RedisBehaviorConsumer:
    def __init__(self, redis, stream, group, consumer, sessions, *, notifier: AsyncEventUpdateNotifier | None = None):
        self.redis = redis
        self.stream = f"{stream}:behavior-transition"
        self.group = f"{group}:behaviors"
        self.consumer = consumer
        self.sessions = sessions
        self.ingestion = BehaviorIngestion()
        self.claim_cursor = "0-0"
        self.last_expiry = float("-inf")
        self.notifier = notifier
        self._pending_notifications: set[UUID] = set()

    async def _accept(self, message_id, fields):
        try:
            payload = json.loads(fields["payload"])
            cutoff_raw = await self.redis.get(HISTORY_RESET_CUTOFF_REDIS_KEY) if hasattr(self.redis, "get") else None
            if payload_at_or_before_cutoff(payload, cutoff_raw):
                await self.redis.xack(self.stream, self.group, message_id)
                return
            with self.sessions.begin() as session:
                occurrence_id = self.ingestion.ingest(session, payload).occurrence_id
            # Publish only after commit. A failed publication keeps the stream
            # message pending so replay can publish without inserting another row.
            if self.notifier is not None:
                await self.notifier.publish_behavior(occurrence_id)
        except (MissingBehaviorStart, SQLAlchemyError, EventUpdatePublishError):
            return
        except (ValueError, KeyError, TypeError):
            # Keep a copy for diagnosis; never let a rejected payload block other cameras.
            await self.redis.xadd(f"{self.stream}:rejected", {"message_id": message_id, "reason": "invalid_transition"}, maxlen=2000)
            logger.warning("Rejected behavior transition %s", message_id)
        await self.redis.xack(self.stream, self.group, message_id)

    async def _expire_stale(self):
        try:
            with self.sessions.begin() as session:
                expire_stale_behaviors(session)
                identifiers = {event.occurrence_id for event in session.dirty if isinstance(event, BehaviorOccurrence)}
            self._pending_notifications.update(identifiers)
        except SQLAlchemyError:
            logger.warning("Behavior expiry database temporarily unavailable")

    async def _flush_notifications(self):
        if self.notifier is None:
            self._pending_notifications.clear()
            return
        for occurrence_id in tuple(self._pending_notifications):
            try:
                await self.notifier.publish_behavior(occurrence_id)
            except EventUpdatePublishError:
                logger.warning("Behavior expiry committed without dashboard publication")
                return
            self._pending_notifications.discard(occurrence_id)

    async def run(self):
        try:
            await self.redis.xgroup_create(self.stream, self.group, id="0", mkstream=True)
        except ResponseError as error:
            if "BUSYGROUP" not in str(error):
                raise
        while True:
            if monotonic() - self.last_expiry >= 5:
                await self._expire_stale()
                self.last_expiry = monotonic()
            await self._flush_notifications()
            claimed = await self.redis.xautoclaim(self.stream, self.group, self.consumer, 15000, self.claim_cursor, count=20)
            self.claim_cursor = claimed[0]
            for message_id, fields in claimed[1]:
                await self._accept(message_id, fields)
            for _, batch in await self.redis.xreadgroup(self.group, self.consumer, {self.stream: ">"}, count=20, block=1000):
                for message_id, fields in batch:
                    await self._accept(message_id, fields)
            await asyncio.sleep(0)
