from __future__ import annotations

import time
from collections.abc import Callable


def wait_until_ready(
    probe: Callable[[], None],
    *,
    service_name: str,
    timeout_seconds: float = 60,
    interval_seconds: float = 0.5,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> None:
    """Retry a service probe until success, without exposing exception details."""

    if timeout_seconds < 0:
        raise ValueError("timeout_seconds phải không âm")
    if interval_seconds < 0:
        raise ValueError("interval_seconds phải không âm")

    deadline = monotonic() + timeout_seconds
    attempts = 0
    while True:
        attempts += 1
        try:
            probe()
            return
        except Exception:  # Probe adapters normalize all transient startup failures here.
            if monotonic() >= deadline:
                raise RuntimeError(
                    f"{service_name} chưa sẵn sàng sau {attempts} lần kiểm tra"
                ) from None
            sleep(interval_seconds)

