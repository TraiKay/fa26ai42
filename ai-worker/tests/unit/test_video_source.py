from __future__ import annotations

from collections.abc import Callable

import numpy as np

from app.video.source import FramePacket, LatestFrameBuffer, RTSPVideoSource


class FakeCapture:
    def __init__(self, opened: bool, reads: list[tuple[bool, np.ndarray | None]]) -> None:
        self._opened = opened
        self._reads = iter(reads)
        self.released = False

    def isOpened(self) -> bool:
        return self._opened

    def read(self) -> tuple[bool, np.ndarray | None]:
        return next(self._reads, (False, None))

    def get(self, property_id: int) -> float:
        return 0.0

    def release(self) -> None:
        self.released = True


def capture_factory(captures: list[FakeCapture]) -> Callable[[str], FakeCapture]:
    iterator = iter(captures)
    return lambda source: next(iterator)


def test_latest_frame_buffer_overwrites_old_packet() -> None:
    buffer = LatestFrameBuffer()
    first = FramePacket(np.zeros((2, 2, 3)), 1, 1.0)
    second = FramePacket(np.ones((2, 2, 3)), 2, 2.0)

    buffer.publish(first)
    buffer.publish(second)

    assert buffer.latest() is second


def test_rtsp_failures_sleep_with_capped_exponential_backoff() -> None:
    captures = [FakeCapture(False, []) for _ in range(4)]
    sleeps: list[float] = []
    source = RTSPVideoSource(
        "rtsp://camera/stream",
        reconnect_enabled=True,
        reconnect_initial_delay_seconds=1,
        reconnect_max_delay_seconds=4,
        reconnect_backoff_multiplier=2,
        capture_factory=capture_factory(captures),
        sleeper=sleeps.append,
    )

    assert [source.poll() for _ in range(4)] == [None, None, None, None]
    assert sleeps == [1, 2, 4, 4]


def test_rtsp_success_resets_backoff_and_keeps_only_latest_frame() -> None:
    first_frame = np.zeros((2, 2, 3), dtype=np.uint8)
    second_frame = np.ones((2, 2, 3), dtype=np.uint8)
    captures = [
        FakeCapture(False, []),
        FakeCapture(True, [(True, first_frame), (True, second_frame), (False, None)]),
        FakeCapture(False, []),
    ]
    sleeps: list[float] = []
    times = iter([10.0, 11.0])
    source = RTSPVideoSource(
        "rtsp://camera/stream",
        reconnect_enabled=True,
        reconnect_initial_delay_seconds=1,
        reconnect_max_delay_seconds=8,
        reconnect_backoff_multiplier=2,
        capture_factory=capture_factory(captures),
        sleeper=sleeps.append,
        clock=lambda: next(times),
    )

    assert source.poll() is None
    first = source.poll()
    second = source.poll()
    assert first is not None and first.frame_number == 1
    assert second is not None and second.frame_number == 2
    assert source.latest() is second
    assert np.array_equal(source.latest().frame, second_frame)

    assert source.poll() is None
    assert source.poll() is None
    assert sleeps == [1, 1, 2]


def test_rtsp_without_reconnect_does_not_sleep() -> None:
    source = RTSPVideoSource(
        "rtsp://camera/stream",
        reconnect_enabled=False,
        reconnect_initial_delay_seconds=1,
        reconnect_max_delay_seconds=4,
        reconnect_backoff_multiplier=2,
        capture_factory=capture_factory([FakeCapture(False, [])]),
        sleeper=lambda delay: (_ for _ in ()).throw(AssertionError("must not sleep")),
    )

    assert source.poll() is None
    assert source.stopped


def test_rtsp_carries_a_separate_monotonic_tracking_clock() -> None:
    frame = np.zeros((2, 2, 3), dtype=np.uint8)
    utc_times = iter([1700000000.5, 1700000000.0])
    tracking_times = iter([100.0, 100.5])
    source = RTSPVideoSource(
        "rtsp://camera/stream", reconnect_enabled=False, reconnect_initial_delay_seconds=1,
        reconnect_max_delay_seconds=4, reconnect_backoff_multiplier=2,
        capture_factory=capture_factory([FakeCapture(True, [(True, frame), (True, frame)])]),
        clock=lambda: next(utc_times), tracking_clock=lambda: next(tracking_times),
    )
    first, second = source.poll(), source.poll()
    assert first.source_time_seconds > second.source_time_seconds
    assert second.tracking_time_seconds - first.tracking_time_seconds == 0.5


def test_close_releases_capture() -> None:
    capture = FakeCapture(True, [])
    source = RTSPVideoSource(
        "rtsp://camera/stream",
        reconnect_enabled=True,
        reconnect_initial_delay_seconds=1,
        reconnect_max_delay_seconds=4,
        reconnect_backoff_multiplier=2,
        capture_factory=capture_factory([capture]),
        sleeper=lambda delay: None,
    )
    source.poll()

    source.close()

    assert capture.released
    assert source.stopped


def test_latest_frame_buffer_wait_latest_wakes_immediately_on_publish() -> None:
    from threading import Thread
    buffer = LatestFrameBuffer()
    first = FramePacket(np.zeros((2, 2, 3)), 1, 1.0)
    second = FramePacket(np.ones((2, 2, 3)), 2, 2.0)
    buffer.publish(first)
    assert buffer.wait_latest(0, 0.5) is first

    def delayed_publish() -> None:
        buffer.publish(second)

    worker = Thread(target=delayed_publish, daemon=True)
    worker.start()
    woken = buffer.wait_latest(1, 1.0)
    worker.join(timeout=1.0)
    assert woken is second
    buffer.notify()
