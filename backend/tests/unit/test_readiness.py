from __future__ import annotations

import pytest

from fa26ai42_backend.readiness import wait_until_ready


def test_wait_until_ready_retries_transient_startup_failures() -> None:
    attempts = 0
    sleeps: list[float] = []

    def probe() -> None:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise ConnectionError("service is starting")

    wait_until_ready(
        probe,
        service_name="PostgreSQL test",
        timeout_seconds=5,
        interval_seconds=0.25,
        sleep=sleeps.append,
    )

    assert attempts == 3
    assert sleeps == [0.25, 0.25]


def test_wait_until_ready_has_bounded_timeout_without_leaking_cause() -> None:
    with pytest.raises(RuntimeError, match="Redis test chưa sẵn sàng") as error:
        wait_until_ready(
            lambda: (_ for _ in ()).throw(ConnectionError("redis://:secret@host")),
            service_name="Redis test",
            timeout_seconds=0,
            interval_seconds=0,
            sleep=lambda _: None,
        )

    assert "secret" not in str(error.value)
