"""MP4 and reconnecting RTSP sources with a latest-frame buffer."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Condition, Event
from typing import Protocol

import cv2
import numpy as np


class Capture(Protocol):
    def isOpened(self) -> bool: ...

    def read(self) -> tuple[bool, np.ndarray | None]: ...

    def get(self, property_id: int) -> float: ...

    def release(self) -> None: ...


@dataclass(frozen=True, slots=True)
class FramePacket:
    frame: np.ndarray
    frame_number: int
    source_time_seconds: float
    tracking_time_seconds: float | None = None


class LatestFrameBuffer:
    """Thread-safe one-slot buffer; publishing drops the previous frame."""

    def __init__(self) -> None:
        self._packet: FramePacket | None = None
        self._condition = Condition()

    def publish(self, packet: FramePacket) -> None:
        with self._condition:
            self._packet = packet
            self._condition.notify_all()

    def latest(self) -> FramePacket | None:
        with self._condition:
            return self._packet

    def wait_latest(self, last_sequence: int, timeout: float) -> FramePacket | None:
        with self._condition:
            packet = self._packet
            if packet is not None and packet.frame_number != last_sequence:
                return packet
            self._condition.wait(timeout=timeout)
            return self._packet

    def notify(self) -> None:
        with self._condition:
            self._condition.notify_all()


class MP4VideoSource:
    """Sequential file reader preserving the video's source timestamp."""

    def __init__(
        self,
        path: str | Path,
        capture_factory: Callable[[str], Capture] = cv2.VideoCapture,
    ) -> None:
        self.path = Path(path)
        self._capture: Capture = capture_factory(str(self.path))
        if not self._capture.isOpened():
            self._capture.release()
            raise RuntimeError(f"cannot open video file: {self.path}")
        self._frame_number = 0
        self._buffer = LatestFrameBuffer()
        self.stopped = False

    def read(self) -> FramePacket | None:
        if self.stopped:
            return None
        success, frame = self._capture.read()
        if not success or frame is None:
            self.close()
            return None
        self._frame_number += 1
        source_time = max(0.0, self._capture.get(cv2.CAP_PROP_POS_MSEC) / 1000.0)
        packet = FramePacket(frame, self._frame_number, source_time)
        self._buffer.publish(packet)
        return packet

    def latest(self) -> FramePacket | None:
        return self._buffer.latest()

    @property
    def fps(self) -> float:
        return self._capture.get(cv2.CAP_PROP_FPS)

    def close(self) -> None:
        if not self.stopped:
            self._capture.release()
            self.stopped = True

    def __enter__(self) -> MP4VideoSource:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class MP4Replay:
    """Publish the latest frame due on an MP4 playback timeline."""

    def __init__(self, source: MP4VideoSource, started_at: float) -> None:
        self._source = source
        self._started_at = started_at
        self._buffer = LatestFrameBuffer()
        self._finished = Event()
        self.fps = source.fps

    def run(self, stop_event: Event) -> None:
        try:
            while not stop_event.is_set():
                packet = self._source.read()
                if packet is None or stop_event.wait(
                    max(0, self._started_at + packet.source_time_seconds - time.monotonic())
                ):
                    break
                self._buffer.publish(packet)
        finally:
            self._finished.set()
            self._buffer.notify()

    def latest(self) -> FramePacket | None:
        return self._buffer.latest()

    def wait_latest(self, last_sequence: int, timeout: float) -> FramePacket | None:
        return self._buffer.wait_latest(last_sequence, timeout)

    @property
    def stopped(self) -> bool:
        return self._finished.is_set()

    def close(self) -> None:
        self._source.close()


class RTSPVideoSource:
    """Polling RTSP reader with bounded reconnect delay and one-frame storage."""

    def __init__(
        self,
        source: str,
        *,
        reconnect_enabled: bool,
        reconnect_initial_delay_seconds: float,
        reconnect_max_delay_seconds: float,
        reconnect_backoff_multiplier: float,
        capture_factory: Callable[[str], Capture] = cv2.VideoCapture,
        sleeper: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        tracking_clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if reconnect_initial_delay_seconds < 0:
            raise ValueError("initial reconnect delay cannot be negative")
        if reconnect_initial_delay_seconds > reconnect_max_delay_seconds:
            raise ValueError("initial reconnect delay cannot exceed maximum delay")
        if reconnect_backoff_multiplier < 1:
            raise ValueError("reconnect backoff multiplier must be at least one")
        self.source = source
        self.reconnect_enabled = reconnect_enabled
        self.initial_delay = reconnect_initial_delay_seconds
        self.maximum_delay = reconnect_max_delay_seconds
        self.multiplier = reconnect_backoff_multiplier
        self._capture_factory = capture_factory
        self._sleeper = sleeper
        self._clock = clock
        self._tracking_clock = tracking_clock
        self._capture: Capture | None = None
        self._next_delay = self.initial_delay
        self._frame_number = 0
        self._buffer = LatestFrameBuffer()
        self.stopped = False

    def _disconnect(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def _wait_before_retry(self) -> None:
        if not self.reconnect_enabled:
            self.stopped = True
            return
        self._sleeper(self._next_delay)
        self._next_delay = min(self.maximum_delay, self._next_delay * self.multiplier)

    def poll(self) -> FramePacket | None:
        """Read one frame or perform one bounded reconnect attempt."""

        if self.stopped:
            return None
        if self._capture is None:
            self._capture = self._capture_factory(self.source)
            if not self._capture.isOpened():
                self._disconnect()
                self._wait_before_retry()
                return None

        success, frame = self._capture.read()
        if not success or frame is None:
            self._disconnect()
            self._wait_before_retry()
            return None

        self._next_delay = self.initial_delay
        self._frame_number += 1
        packet = FramePacket(frame, self._frame_number, self._clock(), self._tracking_clock())
        self._buffer.publish(packet)
        return packet

    def latest(self) -> FramePacket | None:
        return self._buffer.latest()

    def wait_latest(self, last_sequence: int, timeout: float) -> FramePacket | None:
        return self._buffer.wait_latest(last_sequence, timeout)

    def run(self, stop_event: Event) -> None:
        """Continuously publish frames until stopped by the caller."""

        while not stop_event.is_set() and not self.stopped:
            self.poll()
        self.close()

    def close(self) -> None:
        self._disconnect()
        self.stopped = True
        self._buffer.notify()
