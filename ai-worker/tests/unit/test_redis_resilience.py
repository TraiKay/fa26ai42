from __future__ import annotations

from threading import Event

import pytest
from redis.exceptions import BusyLoadingError, ConnectionError as RedisConnectionError, TimeoutError as RedisTimeoutError

from app import runtime
from app.redis_resilience import RedisReconnectPolicy, run_poll_loop_with_redis_reconnect


def test_ai_worker_redis_reconnect_policy_validation_and_delay() -> None:
    with pytest.raises(ValueError, match="finite"):
        RedisReconnectPolicy(float("inf"), 10.0, 2.0, 0.2)
    with pytest.raises(ValueError, match="Invalid Redis reconnect"):
        RedisReconnectPolicy(2.0, 1.0, 2.0, 0.2)
    with pytest.raises(ValueError, match="backoff_multiplier"):
        RedisReconnectPolicy(1.0, 5.0, 0.5, 0.2)
    with pytest.raises(ValueError, match="jitter_ratio"):
        RedisReconnectPolicy(1.0, 5.0, 2.0, -0.1)

    policy = RedisReconnectPolicy.from_environment({
        "REDIS_RECONNECT_INITIAL_SECONDS": "2.0",
        "REDIS_RECONNECT_MAX_SECONDS": "6.0",
        "REDIS_RECONNECT_BACKOFF_MULTIPLIER": "2.0",
        "REDIS_RECONNECT_JITTER_RATIO": "0.0",
    })
    assert policy.delay_for(0) == 2.0
    assert policy.delay_for(1) == 4.0
    assert policy.delay_for(2) == 6.0

    jittered = RedisReconnectPolicy(1.0, 5.0, 2.0, 0.2)
    assert jittered.delay_for(0, rng=lambda: 0.0) == pytest.approx(0.8)
    assert jittered.delay_for(0, rng=lambda: 1.0) == pytest.approx(1.2)


def test_run_poll_loop_backs_off_and_resets_after_success() -> None:
    waits: list[float] = []
    messages: list[str] = []
    stop = Event()

    class TrackWaitEvent:
        def is_set(self) -> bool:
            return stop.is_set()

        def wait(self, timeout: float | None = None) -> bool:
            waits.append(timeout or 0.0)
            return stop.is_set()

    calls = 0

    def step() -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RedisConnectionError("down")
        if calls == 2:
            raise BusyLoadingError("loading")
        if calls == 3:
            return
        if calls == 4:
            raise RedisTimeoutError("timeout")
        stop.set()

    policy = RedisReconnectPolicy(1.0, 4.0, 2.0, 0.0)
    run_poll_loop_with_redis_reconnect(
        step,
        policy,
        stop_event=TrackWaitEvent(),  # type: ignore[arg-type]
        poll_interval_seconds=0.5,
        reporter=messages.append,
    )
    assert waits == [1.0, 2.0, 0.5, 1.0, 0.5]
    assert len(messages) == 3
    assert "ConnectionError" in messages[0]
    assert "BusyLoadingError" in messages[1]
    assert "TimeoutError" in messages[2]


def test_runtime_run_survives_transient_redis_errors_and_defers_heartbeat(tmp_path, monkeypatch) -> None:
    stop = Event()
    hb = tmp_path / "ai-heartbeat"
    calls = 0
    reconciled: list[dict] = []

    class FlakyRedis:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def get(self, _key: str):
            nonlocal calls
            calls += 1
            if calls == 1:
                assert not hb.exists()
                raise BusyLoadingError("Redis is loading the dataset in memory")
            if calls == 2:
                assert not hb.exists()
                raise RedisConnectionError("Connection refused")
            return '{"cameras":[],"overrides":[]}'

    class FakeFleet:
        def __init__(self, _process) -> None:
            self.hot = False

        def enable_hot_policy(self) -> None:
            self.hot = True

        def reconcile(self, snapshot: dict) -> None:
            reconciled.append(snapshot)
            stop.set()

        def close(self) -> None:
            pass

    monkeypatch.setattr(runtime, "Event", lambda: stop)
    monkeypatch.setattr(runtime.signal, "signal", lambda *_: None)
    monkeypatch.setattr(runtime.Redis, "from_url", lambda *_, **__: FlakyRedis())
    monkeypatch.setattr(runtime, "CameraFleet", FakeFleet)

    for key, value in {
        "REDIS_HOST": "127.0.0.1",
        "REDIS_PORT": "56379",
        "REDIS_DATABASE": "12",
        "WORKER_CONFIG_KEY": "worker-runtime-v1",
        "HEARTBEAT_PATH": str(hb),
        "REDIS_RECONNECT_INITIAL_SECONDS": "0.01",
        "REDIS_RECONNECT_MAX_SECONDS": "0.02",
        "REDIS_RECONNECT_JITTER_RATIO": "0.0",
    }.items():
        monkeypatch.setenv(key, value)

    runtime.run()
    assert calls == 3
    assert hb.exists()
    assert reconciled == [{"cameras": [], "overrides": []}]

