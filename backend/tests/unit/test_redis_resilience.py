from __future__ import annotations

import asyncio
from contextlib import contextmanager
import importlib.util
from pathlib import Path
import sys
from threading import Event
from types import SimpleNamespace

import pytest
from redis.exceptions import BusyLoadingError, ConnectionError as RedisConnectionError, TimeoutError as RedisTimeoutError

from fa26ai42_backend.redis_resilience import (
    RedisReconnectPolicy,
    run_async_with_redis_reconnect,
    run_sync_with_redis_reconnect,
)
from fa26ai42_backend.settings import Settings


def _load_script_module(script_name: str):
    path = Path(__file__).resolve().parents[2] / "scripts" / script_name
    spec = importlib.util.spec_from_file_location(f"script_{path.stem}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_redis_reconnect_policy_validation_and_backoff_bounds() -> None:
    with pytest.raises(ValueError, match="finite"):
        RedisReconnectPolicy(float("nan"), 10.0, 2.0, 0.2)
    with pytest.raises(ValueError, match="Invalid Redis reconnect"):
        RedisReconnectPolicy(0.0, 10.0, 2.0, 0.2)
    with pytest.raises(ValueError, match="Invalid Redis reconnect"):
        RedisReconnectPolicy(5.0, 2.0, 2.0, 0.2)
    with pytest.raises(ValueError, match="backoff_multiplier"):
        RedisReconnectPolicy(1.0, 10.0, 0.5, 0.2)
    with pytest.raises(ValueError, match="jitter_ratio"):
        RedisReconnectPolicy(1.0, 10.0, 2.0, 1.5)

    settings = Settings(
        _env_file=None,
        jwt_secret="x" * 48,
        redis_reconnect_initial_seconds=1.5,
        redis_reconnect_max_seconds=6.0,
        redis_reconnect_backoff_multiplier=2.0,
        redis_reconnect_jitter_ratio=0.0,
    )
    no_jitter = RedisReconnectPolicy.from_settings(settings)
    assert no_jitter.delay_for(0) == 1.5
    assert no_jitter.delay_for(1) == 3.0
    assert no_jitter.delay_for(5) == 6.0

    with_jitter = RedisReconnectPolicy(1.0, 4.0, 2.0, 0.25)
    assert with_jitter.delay_for(0, rng=lambda: 0.0) == pytest.approx(0.75)
    assert with_jitter.delay_for(10, rng=lambda: 1.0) == pytest.approx(4.0)


def test_run_sync_with_redis_reconnect_recovers_resets_attempt_and_handles_stop() -> None:
    policy = RedisReconnectPolicy(1.0, 4.0, 2.0, 0.0)
    sleeps: list[float] = []
    stop = Event()
    closed = 0
    steps = 0

    @contextmanager
    def client_factory():
        nonlocal closed
        try:
            yield SimpleNamespace()
        finally:
            closed += 1

    def step(_client):
        nonlocal steps
        steps += 1
        if steps == 1:
            raise RedisConnectionError("redis down")
        if steps == 2:
            raise BusyLoadingError("loading")
        if steps == 3:
            return
        if steps == 4:
            raise RedisTimeoutError("timeout")
        stop.set()

    # Run without stop_event first on steps 1..5 using sleeper + KeyboardInterrupt cleanly
    steps = 0
    closed = 0

    def step_interrupt(_client):
        nonlocal steps
        steps += 1
        if steps == 1:
            raise RedisConnectionError("redis down")
        if steps == 2:
            raise BusyLoadingError("loading")
        if steps == 3:
            return
        if steps == 4:
            raise RedisTimeoutError("timeout")
        raise KeyboardInterrupt()

    run_sync_with_redis_reconnect(
        client_factory,
        step_interrupt,
        policy,
        sleeper=sleeps.append,
        worker_name="test-sync",
    )
    assert sleeps == [1.0, 2.0, 1.0]
    assert closed == 4

    # Stop event interrupts waiting during reconnect backoff
    calls = 0

    def always_down(_client):
        nonlocal calls
        calls += 1
        raise RedisConnectionError("still down")

    stop_fast = Event()

    class InterruptibleEvent:
        def is_set(self) -> bool:
            return stop_fast.is_set()

        def wait(self, timeout: float | None = None) -> bool:
            sleeps.append(timeout or 0.0)
            stop_fast.set()
            return True

    sleeps.clear()
    run_sync_with_redis_reconnect(
        client_factory,
        always_down,
        policy,
        stop_event=InterruptibleEvent(),  # type: ignore[arg-type]
    )
    assert calls == 1
    assert sleeps == [1.0]

    # Stop event continues after wait returns False until step marks it set
    step_runs = 0
    resumed_stop = Event()

    def recover_then_stop(_client):
        nonlocal step_runs
        step_runs += 1
        if step_runs == 1:
            raise RedisConnectionError("blip")
        resumed_stop.set()

    run_sync_with_redis_reconnect(
        client_factory,
        recover_then_stop,
        RedisReconnectPolicy(0.01, 0.02, 2.0, 0.0),
        stop_event=resumed_stop,
    )
    assert step_runs == 2


async def test_run_async_with_redis_reconnect_resets_closes_and_propagates_cancel() -> None:
    policy = RedisReconnectPolicy(1.0, 4.0, 2.0, 0.0)
    sleeps: list[float] = []
    closed_clients = 0
    now = [0.0]
    runs = 0

    class FakeAsyncRedis:
        async def aclose(self) -> None:
            nonlocal closed_clients
            closed_clients += 1

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    async def runner(_client) -> None:
        nonlocal runs
        runs += 1
        if runs == 1:
            now[0] += 0.1
            raise RedisConnectionError("down")
        if runs == 2:
            now[0] += 0.1
            raise BusyLoadingError("loading")
        if runs == 3:
            now[0] += 2.0
            raise RedisTimeoutError("timeout after running healthy")

    await run_async_with_redis_reconnect(
        FakeAsyncRedis,
        runner,
        policy,
        sleeper=fake_sleep,
        clock=lambda: now[0],
        worker_name="test-async",
    )
    assert sleeps == [1.0, 2.0, 1.0]
    assert closed_clients == 4

    async def cancelled_runner(_client) -> None:
        raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        await run_async_with_redis_reconnect(
            FakeAsyncRedis,
            cancelled_runner,
            policy,
            sleeper=fake_sleep,
        )
    assert closed_clients == 5


def test_worker_scripts_survive_transient_redis_outage_without_fake_heartbeat(tmp_path, monkeypatch) -> None:
    export_mod = _load_script_module("export_worker_config.py")
    alert_mod = _load_script_module("run_alert_worker.py")

    hb_export = tmp_path / "exporter-hb"
    monkeypatch.setenv("JWT_SECRET", "x" * 48)
    monkeypatch.setenv("WORKER_CONFIG_KEY", "worker-runtime-v1")
    monkeypatch.setenv("WORKER_CONFIG_POLL_SECONDS", "0.01")
    monkeypatch.setenv("WORKER_CONFIG_TTL_SECONDS", "10")
    monkeypatch.setenv("HEARTBEAT_PATH", str(hb_export))
    monkeypatch.setenv("REDIS_RECONNECT_INITIAL_SECONDS", "0.01")
    monkeypatch.setenv("REDIS_RECONNECT_MAX_SECONDS", "0.05")
    monkeypatch.setenv("REDIS_RECONNECT_JITTER_RATIO", "0.0")
    from fa26ai42_backend.settings import get_settings

    get_settings.cache_clear()

    disposed = 0

    class FakeEngine:
        def dispose(self) -> None:
            nonlocal disposed
            disposed += 1

    @contextmanager
    def fake_session():
        yield SimpleNamespace()

    stop_export = Event()
    publish_calls = 0

    def fake_publish(_session, _redis, _key, *, ttl_seconds: int) -> None:
        nonlocal publish_calls
        assert ttl_seconds == 10
        publish_calls += 1
        if publish_calls == 1:
            assert not hb_export.exists()
            raise RedisConnectionError("redis restarting")
        stop_export.set()

    class FakeSyncRedis:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

    monkeypatch.setattr(export_mod, "create_database_engine", lambda _s: FakeEngine())
    monkeypatch.setattr(export_mod, "create_session_factory", lambda _e: fake_session)
    monkeypatch.setattr(export_mod, "publish_runtime_snapshot", fake_publish)
    monkeypatch.setattr(export_mod.Redis, "from_url", lambda *_, **__: FakeSyncRedis())

    export_mod.run(stop_event=stop_export)
    assert publish_calls == 2
    assert hb_export.exists()
    assert disposed == 1

    # Verify alert worker too
    hb_alert = tmp_path / "alerts-hb"
    monkeypatch.setenv("HEARTBEAT_PATH", str(hb_alert))
    stop_alert = Event()
    alert_calls = 0

    class FakeDeliveryWorker:
        def __init__(self, _sessions, _policy) -> None:
            pass

        def run_once(self, _sender) -> bool:
            nonlocal alert_calls
            alert_calls += 1
            if alert_calls == 1:
                assert not hb_alert.exists()
                raise BusyLoadingError("loading")
            stop_alert.set()
            return False

    monkeypatch.setattr(alert_mod, "create_database_engine", lambda _s: FakeEngine())
    monkeypatch.setattr(alert_mod, "create_session_factory", lambda _e: fake_session)
    monkeypatch.setattr(alert_mod, "DeliveryWorker", FakeDeliveryWorker)
    monkeypatch.setattr(alert_mod, "AlertDispatcher", lambda *_a: SimpleNamespace(send=lambda *_x: None))
    monkeypatch.setattr(alert_mod.Redis, "from_url", lambda *_, **__: FakeSyncRedis())

    alert_mod.run(stop_event=stop_alert)
    assert alert_calls == 2
    assert hb_alert.exists()
    get_settings.cache_clear()


async def test_run_event_consumer_restarts_both_tasks_after_redis_drop(tmp_path, monkeypatch) -> None:
    consumer_mod = _load_script_module("run_event_consumer.py")
    hb = tmp_path / "consumer-hb"
    monkeypatch.setenv("JWT_SECRET", "x" * 48)
    monkeypatch.setenv("HEARTBEAT_PATH", str(hb))
    monkeypatch.setenv("REDIS_RECONNECT_INITIAL_SECONDS", "0.01")
    monkeypatch.setenv("REDIS_RECONNECT_MAX_SECONDS", "0.02")
    monkeypatch.setenv("REDIS_RECONNECT_JITTER_RATIO", "0.0")
    from fa26ai42_backend.settings import get_settings

    get_settings.cache_clear()

    disposed = 0

    class FakeEngine:
        def dispose(self) -> None:
            nonlocal disposed
            disposed += 1

    closed = 0

    class FakeAsyncRedis:
        async def aclose(self) -> None:
            nonlocal closed
            closed += 1

    attempt = 0

    class FakeEventConsumer:
        def __init__(self, *_a, **_kw) -> None:
            pass

        async def consume_once(self, **_kw):
            nonlocal attempt
            attempt += 1
            if attempt == 1:
                assert not hb.exists()
                raise RedisConnectionError("redis lost")
            if attempt == 2:
                return SimpleNamespace(failed=1)
            raise asyncio.CancelledError()

    class FakeBehaviorConsumer:
        def __init__(self, *_a, **_kw) -> None:
            pass

        async def run(self) -> None:
            await asyncio.sleep(10)

    monkeypatch.setattr(consumer_mod, "create_database_engine", lambda _s: FakeEngine())
    monkeypatch.setattr(consumer_mod, "create_session_factory", lambda _e: SimpleNamespace())
    monkeypatch.setattr(consumer_mod, "RedisEventConsumer", FakeEventConsumer)
    monkeypatch.setattr(consumer_mod, "RedisBehaviorConsumer", FakeBehaviorConsumer)
    monkeypatch.setattr(consumer_mod.Redis, "from_url", lambda *_, **__: FakeAsyncRedis())

    with pytest.raises(asyncio.CancelledError):
        await consumer_mod.run()

    assert attempt == 3
    assert hb.exists()
    assert closed == 2
    assert disposed == 1
    get_settings.cache_clear()

