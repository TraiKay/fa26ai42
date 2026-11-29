from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from fa26ai42_backend.alert_config import AlertPolicy, load_alert_policy
from fa26ai42_backend.alert_deliveries import DeliveryWorker, SendDelay, SendResult
from fa26ai42_backend.models import AlertChannel, AlertDelivery


@pytest.fixture()
def policy() -> AlertPolicy:
    return load_alert_policy()


@pytest.fixture()
def now() -> datetime:
    return datetime(2026, 11, 10, tzinfo=UTC)


def enqueue(session_factory, *, enabled: bool = True) -> int:
    with session_factory.begin() as session:
        channel = AlertChannel(name="Dashboard test", channel_type="dashboard", enabled=enabled)
        session.add(channel)
        session.flush()
        delivery = AlertDelivery(channel_id=channel.id, status="pending")
        session.add(delivery)
        session.flush()
        return delivery.id


def delivery_state(session_factory, delivery_id: int):
    with session_factory() as session:
        delivery = session.get(AlertDelivery, delivery_id)
        return (
            delivery.status, delivery.attempt_count, delivery.next_attempt_at,
            delivery.sent_at, delivery.last_error_code,
        )


def test_claim_is_committed_before_sending_and_test_send_ids_are_distinct(session_factory, policy, now):
    delivery_id = enqueue(session_factory)
    with session_factory.begin() as session:
        first = session.get(AlertDelivery, delivery_id)
        second = AlertDelivery(channel_id=first.channel_id, status="pending")
        session.add(second)
        session.flush()
        assert second.id != delivery_id and second.event_id is None
        second_id = second.id

    other = DeliveryWorker(session_factory, policy, lambda: now)

    def send(claim, timeout):
        assert claim.delivery_id == delivery_id and claim.event_id is None
        assert timeout == policy.timeout_seconds
        assert delivery_state(session_factory, delivery_id)[:3] == (
            "sending", 1, now + timedelta(seconds=policy.lease_seconds),
        )
        assert other.run_once(lambda claim, _timeout: (
            SendResult.SENT if claim.delivery_id == second_id else pytest.fail("claim trùng")
        ))
        return SendResult.SENT_WITHOUT_SNAPSHOT

    assert other.run_once(send)
    assert delivery_state(session_factory, delivery_id) == ("sent", 1, None, now, "snapshot_unavailable")
    assert delivery_state(session_factory, second_id) == ("sent", 1, None, now, None)
    assert not other.run_once(lambda *_: pytest.fail("không còn delivery"))


def test_worker_skips_row_locked_by_another_transaction(session_factory, policy, now):
    delivery_id = enqueue(session_factory)
    worker = DeliveryWorker(session_factory, policy, lambda: now)
    with session_factory.begin() as session:
        session.execute(select(AlertDelivery).where(AlertDelivery.id == delivery_id).with_for_update()).one()
        assert not worker.run_once(lambda *_: pytest.fail("delivery đang khóa"))
    assert worker.run_once(lambda *_: SendResult.SENT)


def test_retry_schedule_and_final_failure_redact_sender_error(session_factory, policy, now):
    delivery_id = enqueue(session_factory)
    current = now
    worker = DeliveryWorker(session_factory, policy, lambda: current)

    def transport_error(*_):
        raise RuntimeError("dummy value that must never enter delivery log")

    for attempt, delay in enumerate(policy.retry_delays_seconds, start=1):
        assert worker.run_once(transport_error)
        retry_at = current + timedelta(seconds=delay)
        assert delivery_state(session_factory, delivery_id) == ("pending", attempt, retry_at, None, "temporary_failure")
        assert not worker.run_once(lambda *_: pytest.fail("chưa đến lịch retry"))
        current = retry_at
    assert worker.run_once(transport_error)
    assert delivery_state(session_factory, delivery_id) == (
        "failed", policy.max_attempts, None, None, "temporary_failure",
    )


def test_rate_limited_delivery_can_retry(session_factory, policy, now):
    delivery_id = enqueue(session_factory)
    current = now
    worker = DeliveryWorker(session_factory, policy, lambda: current)
    assert worker.run_once(lambda *_: SendResult.RATE_LIMITED)
    current += timedelta(seconds=policy.retry_delays_seconds[0])
    assert delivery_state(session_factory, delivery_id) == ("rate_limited", 1, current, None, "rate_limited")
    assert worker.run_once(lambda *_: SendResult.PERMANENT_FAILURE)
    assert delivery_state(session_factory, delivery_id) == ("failed", 2, None, None, "permanent_failure")


def test_expired_lease_can_be_reclaimed_and_old_completion_is_ignored(session_factory, policy, now):
    delivery_id = enqueue(session_factory)
    current = now
    worker = DeliveryWorker(session_factory, policy, lambda: current)

    def slow_sender(*_):
        nonlocal current
        assert not worker.run_once(lambda *_: pytest.fail("lease vẫn còn hiệu lực"))
        current += timedelta(seconds=policy.lease_seconds)
        assert worker.run_once(lambda *_: SendResult.SENT)
        return SendResult.PERMANENT_FAILURE

    assert worker.run_once(slow_sender)
    assert delivery_state(session_factory, delivery_id) == ("sent", 2, None, current, None)


@pytest.mark.parametrize("reason", ["channel_disabled", "attempts_exhausted"])
def test_worker_closes_unsendable_deliveries(session_factory, policy, now, reason):
    delivery_id = enqueue(session_factory, enabled=reason != "channel_disabled")
    attempts = 0
    if reason == "attempts_exhausted":
        attempts = policy.max_attempts
        with session_factory.begin() as session:
            delivery = session.get(AlertDelivery, delivery_id)
            delivery.status = "sending"
            delivery.attempt_count = attempts
            delivery.next_attempt_at = now
    worker = DeliveryWorker(session_factory, policy, lambda: now)
    assert worker.run_once(lambda *_: pytest.fail("delivery không còn được gửi"))
    assert delivery_state(session_factory, delivery_id) == ("failed", attempts, None, None, reason)


def test_default_clock_records_wall_time(session_factory, policy):
    delivery_id = enqueue(session_factory)
    before = datetime.now(UTC)
    worker = DeliveryWorker(session_factory, policy)
    assert worker.run_once(lambda *_: SendResult.SENT)
    sent_at = delivery_state(session_factory, delivery_id)[3]
    assert before <= sent_at <= datetime.now(UTC)


def test_migration_refuses_to_erase_test_delivery_on_rollback(session_factory, engine):
    delivery_id = enqueue(session_factory)
    scripts = ScriptDirectory.from_config(Config("alembic.ini"))
    migration = scripts.get_revision("76ad87b294e0").module
    with engine.begin() as connection:
        with pytest.raises(DBAPIError, match="Cannot downgrade while alert test deliveries exist"):
            with connection.begin_nested(), Operations.context(MigrationContext.configure(connection)):
                migration.downgrade()
        assert connection.execute(
            select(AlertDelivery.event_id).where(AlertDelivery.id == delivery_id)
        ).one() == (None,)


def test_local_quota_deferral_does_not_consume_attempts(session_factory, policy, now):
    delivery_id = enqueue(session_factory)
    current = now
    worker = DeliveryWorker(session_factory, policy, lambda: current)
    assert worker.run_once(lambda *_: SendDelay(60, attempted=False))
    assert delivery_state(session_factory, delivery_id) == (
        "rate_limited", 0, now + timedelta(seconds=60), None, "rate_limited"
    )
    assert not worker.run_once(lambda *_: pytest.fail("chưa đến hạn"))
    current += timedelta(seconds=60)
    assert worker.run_once(lambda *_: SendResult.SENT)
    assert delivery_state(session_factory, delivery_id) == ("sent", 1, None, current, None)


def test_provider_delay_respects_retry_budget(session_factory, policy, now):
    delivery_id = enqueue(session_factory)
    current = now
    worker = DeliveryWorker(session_factory, policy, lambda: current)
    for _ in range(policy.max_attempts):
        assert worker.run_once(lambda *_: SendDelay(90, attempted=True))
        current += timedelta(seconds=90)
    assert delivery_state(session_factory, delivery_id) == (
        "failed", policy.max_attempts, None, None, "rate_limited"
    )
