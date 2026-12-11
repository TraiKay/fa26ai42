"""Redis reconnect backoff policy and polling loop helper for the AI worker."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from math import isfinite
import os
import random
from threading import Event

from redis.exceptions import (
    BusyLoadingError,
    ConnectionError as RedisConnectionError,
    TimeoutError as RedisTimeoutError,
)

TRANSIENT_REDIS_ERRORS = (
    RedisConnectionError,
    BusyLoadingError,
    RedisTimeoutError,
)


@dataclass(frozen=True, slots=True)
class RedisReconnectPolicy:
    """Bounded exponential backoff + jitter configuration loaded from environment."""

    initial_seconds: float
    max_seconds: float
    backoff_multiplier: float
    jitter_ratio: float

    def __post_init__(self) -> None:
        values = (
            self.initial_seconds,
            self.max_seconds,
            self.backoff_multiplier,
            self.jitter_ratio,
        )
        if not all(isfinite(v) for v in values):
            raise ValueError("Redis reconnect policy values must be finite")
        if self.initial_seconds <= 0 or self.max_seconds < self.initial_seconds:
            raise ValueError("Invalid Redis reconnect min/max bounds")
        if self.backoff_multiplier < 1.0:
            raise ValueError("backoff_multiplier must be >= 1.0")
        if not 0.0 <= self.jitter_ratio <= 1.0:
            raise ValueError("jitter_ratio must be in [0.0, 1.0]")

    @classmethod
    def from_environment(
        cls,
        environment: Mapping[str, str] | None = None,
    ) -> RedisReconnectPolicy:
        values = os.environ if environment is None else environment
        return cls(
            initial_seconds=float(values.get("REDIS_RECONNECT_INITIAL_SECONDS", "1.0")),
            max_seconds=float(values.get("REDIS_RECONNECT_MAX_SECONDS", "15.0")),
            backoff_multiplier=float(values.get("REDIS_RECONNECT_BACKOFF_MULTIPLIER", "2.0")),
            jitter_ratio=float(values.get("REDIS_RECONNECT_JITTER_RATIO", "0.2")),
        )

    def delay_for(self, attempt: int, *, rng: Callable[[], float] = random.random) -> float:
        exponent = max(0, attempt)
        base = min(self.max_seconds, self.initial_seconds * (self.backoff_multiplier**exponent))
        if self.jitter_ratio == 0.0:
            return base
        offset = (rng() * 2.0 - 1.0) * self.jitter_ratio * base
        return max(0.0, min(self.max_seconds, base + offset))


def run_poll_loop_with_redis_reconnect(
    step: Callable[[], None],
    policy: RedisReconnectPolicy,
    *,
    stop_event: Event,
    poll_interval_seconds: float = 1.0,
    reporter: Callable[[str], None] = lambda msg: print(msg, flush=True),
    rng: Callable[[], float] = random.random,
) -> None:
    """Poll Redis repeatedly while surviving transient disconnects with backoff."""

    attempt = 0
    while not stop_event.is_set():
        try:
            step()
        except TRANSIENT_REDIS_ERRORS as exc:
            delay = policy.delay_for(attempt, rng=rng)
            attempt += 1
            reporter(
                f"AI worker waiting for Redis reconnect ({type(exc).__name__}, {delay:.2f}s)."
            )
            stop_event.wait(delay)
            continue
        attempt = 0
        stop_event.wait(poll_interval_seconds)

