from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from sqlalchemy import func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.alert_config import AlertPolicy
from fa26ai42_backend.models import AlertChannel, AlertDelivery


def enqueue_event_deliveries(session: Session, event_id: int) -> None:
    statement = insert(AlertDelivery).from_select(
        ("event_id", "channel_id", "status"),
        select(literal(event_id), AlertChannel.id, literal("pending")).where(AlertChannel.enabled),
    )
    session.execute(statement.on_conflict_do_nothing(constraint="uq_alert_delivery_event_channel"))


@dataclass(frozen=True, slots=True)
class DeliveryClaim:
    delivery_id: int
    event_id: int | None
    channel_id: int
    attempt: int
    behavior_occurrence_id: int | None = None


class SendResult(StrEnum):
    SENT = "sent"
    SENT_WITHOUT_SNAPSHOT = "snapshot_unavailable"
    TEMPORARY_FAILURE = "temporary_failure"
    PERMANENT_FAILURE = "permanent_failure"
    RATE_LIMITED = "rate_limited"
    UNCERTAIN = "delivery_outcome_uncertain"
    CONFIGURATION_MISSING = "configuration_missing"


@dataclass(frozen=True, slots=True)
class SendDelay:
    seconds: int
    attempted: bool


class DeliveryWorker:
    """Claim one delivery and call the sender outside the database transaction."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        policy: AlertPolicy,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._sessions = sessions
        self._policy = policy
        self._clock = clock

    def run_once(self, send: Callable[[DeliveryClaim, float], SendResult | SendDelay]) -> bool:
        now = self._clock()
        with self._sessions.begin() as session:
            row = session.execute(
                select(AlertDelivery, AlertChannel.enabled, AlertChannel.channel_type)
                .join(AlertChannel)
                .where(
                    AlertDelivery.status.in_(("pending", "sending", "rate_limited")),
                    or_(AlertDelivery.next_attempt_at.is_(None), AlertDelivery.next_attempt_at <= now),
                )
                .order_by(func.coalesce(AlertDelivery.next_attempt_at, AlertDelivery.created_at), AlertDelivery.id)
                .limit(1)
                .with_for_update(of=AlertDelivery, skip_locked=True)
            ).one_or_none()
            if row is None:
                return False
            delivery, enabled, channel_type = row
            external = channel_type != "dashboard"
            if delivery.status == "sending" and external:
                # A previous process may have reached the provider before losing
                # its lease. Never turn this ambiguity into another outside call.
                delivery.status = "uncertain"
                delivery.next_attempt_at = None
                delivery.last_error_code = SendResult.UNCERTAIN.value
                return True
            if not enabled or delivery.attempt_count >= self._policy.max_attempts:
                delivery.status = "failed"
                delivery.next_attempt_at = None
                delivery.last_error_code = "attempts_exhausted" if enabled else "channel_disabled"
                return True
            delivery.status = "sending"
            delivery.attempt_count += 1
            delivery.next_attempt_at = now + timedelta(seconds=self._policy.lease_seconds)
            claim = DeliveryClaim(delivery.id, delivery.event_id, delivery.channel_id, delivery.attempt_count,
                                  delivery.behavior_occurrence_id)

        try:
            outcome = send(claim, self._policy.timeout_seconds)
        except Exception:
            # Sender exceptions can contain recipient or credential data.
            outcome = SendResult.UNCERTAIN if external else SendResult.TEMPORARY_FAILURE

        self._complete(claim, outcome)
        return True

    def _complete(self, claim: DeliveryClaim, outcome: SendResult | SendDelay) -> None:
        now = self._clock()
        with self._sessions.begin() as session:
            delivery = session.scalar(
                select(AlertDelivery).where(
                    AlertDelivery.id == claim.delivery_id,
                    AlertDelivery.status.in_(("sending", "uncertain")),
                    AlertDelivery.attempt_count == claim.attempt,
                ).with_for_update()
            )
            if delivery is None:
                return
            if delivery.status == "uncertain" and outcome == SendResult.UNCERTAIN:
                return
            delivery.next_attempt_at = None
            if isinstance(outcome, SendDelay):
                delivery.last_error_code = SendResult.RATE_LIMITED.value
                if not outcome.attempted:
                    delivery.attempt_count -= 1
                if delivery.attempt_count >= self._policy.max_attempts:
                    delivery.status = "failed"
                else:
                    delivery.status = "rate_limited"
                    delivery.next_attempt_at = now + timedelta(seconds=outcome.seconds)
                return
            delivery.last_error_code = None if outcome == SendResult.SENT else outcome.value
            if outcome in (SendResult.SENT, SendResult.SENT_WITHOUT_SNAPSHOT):
                delivery.status = "sent"
                delivery.sent_at = now
            elif outcome == SendResult.UNCERTAIN:
                delivery.status = "uncertain"
            elif outcome in (SendResult.PERMANENT_FAILURE, SendResult.CONFIGURATION_MISSING) or claim.attempt >= self._policy.max_attempts:
                delivery.status = "failed"
            else:
                delivery.status = "rate_limited" if outcome == SendResult.RATE_LIMITED else "pending"
                delay = self._policy.retry_delays_seconds[claim.attempt - 1]
                delivery.next_attempt_at = now + timedelta(seconds=delay)
