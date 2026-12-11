from __future__ import annotations

from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest

from app.live.live_frame_publisher import (
    LiveFramePublishError,
    LiveFramePublisher,
    LiveFramePublisherConfig,
)
from app.pipeline import PipelineFrameResult
from app.tracking.track_state_manager import (
    FrameTrackState,
    SemanticEntity,
    TrackSnapshot,
)


class FakeRedis:
    def __init__(
        self,
        *,
        failure: Exception | None = None,
        result: bool = True,
    ) -> None:
        self.failure = failure
        self.result = result
        self.values: list[tuple[str, str]] = []

    def set(self, key: str, value: str) -> bool:
        if self.failure is not None:
            raise self.failure
        self.values.append((key, value))
        return self.result


class SequenceClock:
    def __init__(self, *values: float) -> None:
        self._values = iter(values)

    def __call__(self) -> float:
        return next(self._values)


def empty_result(frame_number: int) -> PipelineFrameResult:
    return PipelineFrameResult(
        frame_number=frame_number,
        observed_at=float(frame_number),
        detection_count=0,
        state=FrameTrackState(tracks=(), entities=()),
        roi_matches=(),
    )


def object_result(
    *,
    confidence: float = 0.9,
    bbox: tuple[float, float, float, float] = (0.0, 0.0, 2.0, 2.0),
    include_track: bool = True,
) -> PipelineFrameResult:
    track = TrackSnapshot(
        canonical_id=1,
        bbox=bbox,
        confidence=confidence,
        stable_class_id=3,
        stable_class_name="person",
        group="people",
        foot_point=(1.0, 2.0),
        class_votes={3: 1},
        raw_track_ids=frozenset({10}),
    )
    entity = SemanticEntity(
        canonical_id=1,
        semantic_class="person",
        group="people",
        bbox=bbox,
        foot_point=(1.0, 2.0),
        confidence=confidence,
        member_canonical_ids=(1,),
    )
    return PipelineFrameResult(
        frame_number=1,
        observed_at=1.0,
        detection_count=1,
        state=FrameTrackState(
            tracks=(track,) if include_track else (),
            entities=(entity,),
        ),
        roi_matches=(),
    )


def config(media_root: Path, *, max_publish_fps: float = 5.0) -> LiveFramePublisherConfig:
    return LiveFramePublisherConfig(
        media_root=media_root,
        redis_key_prefix="live-frame-v1",
        max_publish_fps=max_publish_fps,
        jpeg_quality=90,
    )


def test_runtime_config_reads_environment_and_rejects_invalid_values(tmp_path: Path) -> None:
    loaded = LiveFramePublisherConfig.from_environment(
        {
            "MEDIA_ROOT": str(tmp_path),
            "REDIS_LIVE_FRAME_PREFIX": "camera-live",
            "LIVE_FRAME_MAX_PUBLISH_FPS": "4.5",
            "LIVE_FRAME_JPEG_QUALITY": "88",
            "LIVE_FRAME_TTL_SECONDS": "45",
        }
    )

    assert loaded == LiveFramePublisherConfig(tmp_path, "camera-live", 4.5, 88, 45)

    invalid_environments = (
        {"LIVE_FRAME_MAX_PUBLISH_FPS": "0"},
        {"LIVE_FRAME_JPEG_QUALITY": "101"},
        {"REDIS_LIVE_FRAME_PREFIX": ""},
        {"LIVE_FRAME_TTL_SECONDS": "0"},
    )
    for environment in invalid_environments:
        with pytest.raises(ValueError):
            LiveFramePublisherConfig.from_environment(environment)


def test_runtime_config_uses_environment_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "MEDIA_ROOT",
        "REDIS_LIVE_FRAME_PREFIX",
        "LIVE_FRAME_MAX_PUBLISH_FPS",
        "LIVE_FRAME_JPEG_QUALITY",
        "LIVE_FRAME_TTL_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)

    assert LiveFramePublisherConfig.from_environment() == LiveFramePublisherConfig(
        Path("media"), "live-frame-v1", 5.0, 90, 30
    )


def test_publish_rate_limit_uses_monotonic_clock_and_preserves_latest_sequence(
    tmp_path: Path,
) -> None:
    redis = FakeRedis()
    publisher = LiveFramePublisher(
        redis,
        config(tmp_path, max_publish_fps=10.0),
        camera_id=uuid4(),
        camera_session_id=uuid4(),
        clock=SequenceClock(10.0, 10.05, 10.10),
    )
    frame = np.zeros((12, 16, 3), dtype=np.uint8)
    captured_at = datetime(2026, 11, 4, 1, 2, 3, tzinfo=UTC)

    first = publisher.publish(frame, empty_result(1), captured_at=captured_at)
    skipped = publisher.publish(frame, empty_result(2), captured_at=captured_at)
    third = publisher.publish(frame, empty_result(3), captured_at=captured_at)

    assert first is not None and first.metadata["frame_sequence"] == 1
    assert skipped is None
    assert third is not None and third.metadata["frame_sequence"] == 3
    assert len(redis.values) == 2


def test_publish_rejects_non_monotonic_sequence_after_success(tmp_path: Path) -> None:
    publisher = LiveFramePublisher(
        FakeRedis(),
        config(tmp_path),
        camera_id=uuid4(),
        camera_session_id=uuid4(),
        clock=SequenceClock(1.0, 2.0),
    )
    frame = np.zeros((4, 4, 3), dtype=np.uint8)
    captured_at = datetime(2026, 11, 4, tzinfo=UTC)

    assert publisher.publish(frame, empty_result(5), captured_at=captured_at) is not None
    with pytest.raises(ValueError, match="monotonic"):
        publisher.publish(frame, empty_result(4), captured_at=captured_at)


def test_publish_rejects_invalid_frame_and_naive_timestamp(tmp_path: Path) -> None:
    publisher = LiveFramePublisher(
        FakeRedis(),
        config(tmp_path),
        camera_id=uuid4(),
        camera_session_id=uuid4(),
    )
    aware = datetime(2026, 11, 4, tzinfo=UTC)

    with pytest.raises(ValueError, match="frame"):
        publisher.publish(np.empty((0, 0, 3), dtype=np.uint8), empty_result(1), captured_at=aware)
    with pytest.raises(ValueError, match="frame"):
        publisher.publish(np.empty((1,), dtype=np.uint8), empty_result(1), captured_at=aware)
    with pytest.raises(ValueError, match="frame"):
        publisher.publish(np.empty((1, 0, 3), dtype=np.uint8), empty_result(1), captured_at=aware)
    with pytest.raises(ValueError, match="timezone"):
        publisher.publish(
            np.zeros((2, 2, 3), dtype=np.uint8),
            empty_result(1),
            captured_at=datetime(2026, 11, 4),
        )
    with pytest.raises(ValueError, match="frame_sequence"):
        publisher.publish(
            np.zeros((2, 2, 3), dtype=np.uint8),
            empty_result(-1),
            captured_at=aware,
        )

    class NoOffset(tzinfo):
        def utcoffset(self, _value: datetime | None) -> timedelta | None:
            return None

        def dst(self, _value: datetime | None) -> timedelta | None:
            return None

    with pytest.raises(ValueError, match="timezone"):
        publisher.publish(
            np.zeros((2, 2, 3), dtype=np.uint8),
            empty_result(1),
            captured_at=datetime(2026, 11, 4, tzinfo=NoOffset()),
        )


@pytest.mark.parametrize(
    "result",
    (
        object_result(confidence=1.1),
        object_result(bbox=(2.0, 0.0, 1.0, 2.0)),
        object_result(bbox=(0.0, 2.0, 2.0, 1.0)),
        object_result(include_track=False),
    ),
)
def test_publish_rejects_invalid_pipeline_objects(
    tmp_path: Path,
    result: PipelineFrameResult,
) -> None:
    publisher = LiveFramePublisher(
        FakeRedis(),
        config(tmp_path),
        camera_id=uuid4(),
        camera_session_id=uuid4(),
    )
    with pytest.raises(LiveFramePublishError):
        publisher.publish(
            np.zeros((4, 4, 3), dtype=np.uint8),
            result,
            captured_at=datetime(2026, 11, 4, tzinfo=UTC),
        )


def test_publish_wraps_jpeg_and_redis_failures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import cv2

    frame = np.zeros((4, 4, 3), dtype=np.uint8)
    captured_at = datetime(2026, 11, 4, tzinfo=UTC)
    jpeg_failure = LiveFramePublisher(
        FakeRedis(),
        config(tmp_path),
        camera_id=uuid4(),
        camera_session_id=uuid4(),
    )
    monkeypatch.setattr(cv2, "imencode", lambda *_args, **_kwargs: (False, None))
    with pytest.raises(LiveFramePublishError, match="JPEG"):
        jpeg_failure.publish(frame, empty_result(1), captured_at=captured_at)

    monkeypatch.undo()
    redis_failure = LiveFramePublisher(
        FakeRedis(failure=RuntimeError("internal redis detail")),
        config(tmp_path),
        camera_id=uuid4(),
        camera_session_id=uuid4(),
    )
    with pytest.raises(LiveFramePublishError, match="Redis") as error:
        redis_failure.publish(frame, empty_result(1), captured_at=captured_at)
    assert "internal redis detail" not in str(error.value)

    rejected = LiveFramePublisher(
        FakeRedis(result=False),
        config(tmp_path),
        camera_id=uuid4(),
        camera_session_id=uuid4(),
    )
    with pytest.raises(LiveFramePublishError, match="Redis"):
        rejected.publish(frame, empty_result(1), captured_at=captured_at)


def test_publish_wraps_missing_encoded_buffer_and_file_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import cv2

    frame = np.zeros((4, 4, 3), dtype=np.uint8)
    captured_at = datetime(2026, 11, 4, tzinfo=UTC)
    publisher = LiveFramePublisher(
        FakeRedis(),
        config(tmp_path),
        camera_id=uuid4(),
        camera_session_id=uuid4(),
    )

    monkeypatch.setattr(cv2, "imencode", lambda *_args, **_kwargs: (True, None))
    with pytest.raises(LiveFramePublishError, match="JPEG"):
        publisher.publish(frame, empty_result(1), captured_at=captured_at)

    monkeypatch.undo()

    def fail_write(_path: Path, _data: bytes) -> int:
        raise OSError("private filesystem detail")

    monkeypatch.setattr(Path, "write_bytes", fail_write)
    with pytest.raises(LiveFramePublishError, match="ghi JPEG") as error:
        publisher.publish(frame, empty_result(1), captured_at=captured_at)
    assert "private filesystem detail" not in str(error.value)


def test_publish_passes_ttl_when_redis_supports_ex(tmp_path: Path) -> None:
    class FakeTtlRedis:
        def __init__(self) -> None:
            self.calls: list[tuple[str, str, int | None]] = []

        def set(self, key: str, value: str, ex: int | None = None) -> bool:
            self.calls.append((key, value, ex))
            return True

    redis = FakeTtlRedis()
    camera_id = uuid4()
    publisher = LiveFramePublisher(
        redis,
        LiveFramePublisherConfig(tmp_path, "live-frame-v1", 5.0, 90, ttl_seconds=42),
        camera_id=camera_id,
        camera_session_id=uuid4(),
    )
    result = publisher.publish(
        np.zeros((4, 4, 3), dtype=np.uint8),
        empty_result(1),
        captured_at=datetime(2026, 11, 4, tzinfo=UTC),
    )
    assert result is not None
    assert len(redis.calls) == 1
    key, _value, ex = redis.calls[0]
    assert key == f"live-frame-v1:{camera_id}"
    assert ex == 42
