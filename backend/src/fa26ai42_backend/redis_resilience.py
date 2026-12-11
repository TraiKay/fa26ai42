"""Shared Redis reconnect helpers with exponential backoff and jitter."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import logging
from math import isfinite
import random
from threading import Event
import time
from typing import Any

from redis.exceptions import (
    BusyLoadingError,
    ConnectionError as RedisConnectionError,
    TimeoutError as RedisTimeoutError,
)

from fa26ai42_backend.settings import Settings

TRANSIENT_REDIS_ERRORS = (
    RedisConnectionError,
    BusyLoadingError,
    RedisTimeoutError,
)


@dataclass(frozen=True, slots=True)
class RedisReconnectPolicy:
    """Bounded exponential backoff + jitter configuration for Redis workers."""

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
    def from_settings(cls, settings: Settings) -> RedisReconnectPolicy:
        return cls(
            initial_seconds=settings.redis_reconnect_initial_seconds,
            max_seconds=settings.redis_reconnect_max_seconds,
            backoff_multiplier=settings.redis_reconnect_backoff_multiplier,
            jitter_ratio=settings.redis_reconnect_jitter_ratio,
        )

    def delay_for(self, attempt: int, *, rng: Callable[[], float] = random.random) -> float:
        exponent = max(0, attempt)
        base = min(self.max_seconds, self.initial_seconds * (self.backoff_multiplier**exponent))
        if self.jitter_ratio == 0.0:
            return base
        offset = (rng() * 2.0 - 1.0) * self.jitter_ratio * base
        return max(0.0, min(self.max_seconds, base + offset))


def run_sync_with_redis_reconnect(
    client_factory: Callable[[], Any],
    step: Callable[[Any], None],
    policy: RedisReconnectPolicy,
    *,
    stop_event: Event | None = None,
    sleeper: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
    worker_name: str = "redis-worker",
    rng: Callable[[], float] = random.random,
) -> None:
    """Keep a synchronous Redis worker alive across transient Redis outages."""

    attempt = 0
    active_logger = logger or logging.getLogger(__name__)
    while stop_event is None or not stop_event.is_set():
        try:
            with client_factory() as client:
                while stop_event is None or not stop_event.is_set():
                    step(client)
                    attempt = 0
        except KeyboardInterrupt:
            return
        except TRANSIENT_REDIS_ERRORS as exc:
            delay = policy.delay_for(attempt, rng=rng)
            attempt += 1
            active_logger.warning(
                "%s Redis unavailable (%s); reconnecting in %.2fs",
                worker_name,
                type(exc).__name__,
                delay,
            )
            if stop_event is not None:
                if stop_event.wait(delay):
                    return
            else:
                sleeper(delay)


async def run_async_with_redis_reconnect(
    client_factory: Callable[[], Any],
    runner: Callable[[Any], Awaitable[None]],
    policy: RedisReconnectPolicy,
    *,
    sleeper: Callable[[float], Awaitable[None]] = asyncio.sleep,
    clock: Callable[[], float] = time.monotonic,
    logger: logging.Logger | None = None,
    worker_name: str = "redis-async-worker",
    rng: Callable[[], float] = random.random,
) -> None:
    """Keep an async Redis worker alive across transient Redis outages."""

    attempt = 0
    active_logger = logger or logging.getLogger(__name__)
    while True:
        started_at = clock()
        client = client_factory()
        try:
            await runner(client)
            return
        except asyncio.CancelledError:
            raise
        except TRANSIENT_REDIS_ERRORS as exc:
            if clock() - started_at >= policy.initial_seconds:
                attempt = 0
            delay = policy.delay_for(attempt, rng=rng)
            attempt += 1
            active_logger.warning(
                "%s Redis unavailable (%s); reconnecting in %.2fs",
                worker_name,
                type(exc).__name__,
                delay,
            )
            await sleeper(delay)
        finally:
            await client.aclose()

