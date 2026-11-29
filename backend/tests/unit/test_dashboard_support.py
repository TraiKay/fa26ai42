from __future__ import annotations

import copy
import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from redis.exceptions import RedisError

from fa26ai42_backend.event_realtime import (
    EventUpdatePublishError,
    EventUpdateReadError,
    RedisAsyncEventUpdateNotifier,
    RedisEventUpdateBroker,
)
from fa26ai42_backend.live_frames import (
    LiveFrameUnavailable,
    RedisLiveFrameStore,
    resolve_live_frame_image,
    validate_live_frame,
)
from fa26ai42_backend.schemas import LiveFrameResponse


EXAMPLE = (
    Path(__file__).resolve().parents[3]
    / "docs"
    / "contracts"
    / "examples"
    / "live-frame-v1.json"
)


def live_frame_payload() -> dict[str, object]:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


class FakeSyncRedis:
    def __init__(self, *, add_result: object = "1-0", reads: list[object] | None = None):
        self.add_result = add_result
        self.reads = list(reads or [])
        self.read_requests: list[dict[str, str]] = []

    def xadd(self, _stream: str, _fields: dict[str, str]) -> object:
        if isinstance(self.add_result, Exception):
            raise self.add_result
        return self.add_result

    def xread(self, streams: dict[str, str], **_kwargs: object) -> object:
        self.read_requests.append(streams)
        result = self.reads.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def test_sync_event_update_broker_covers_transport_and_cursor_edges() -> None:
    event_id = uuid4()
    redis = FakeSyncRedis(
        add_result=b"7-0",
        reads=[
            [],
            [
                (
                    b"updates",
                    [
                        (b"1-0", {b"event_id": str(event_id).encode()}),
                        ("2-0", {"event_id": "invalid"}),
                        ("3-0", {"event_id": str(event_id)}),
                    ],
                )
            ],
            RedisError("read failed"),
        ],
    )
    broker = RedisEventUpdateBroker(redis, "updates", block_milliseconds=100)  # type: ignore[arg-type]

    assert broker.publish(event_id) == "7-0"
    iterator = broker.iter_event_ids(None)
    assert next(iterator) == (None, None)
    assert next(iterator) == ("1-0", event_id)
    assert next(iterator) == ("3-0", event_id)
    with pytest.raises(EventUpdateReadError):
        next(iterator)
    assert redis.read_requests[0] == {"updates": "$"}

    string_broker = RedisEventUpdateBroker(
        FakeSyncRedis(add_result="8-0"), "updates", block_milliseconds=100  # type: ignore[arg-type]
    )
    assert string_broker.publish(event_id) == "8-0"

    failing = RedisEventUpdateBroker(
        FakeSyncRedis(add_result=RedisError("write failed")),  # type: ignore[arg-type]
        "updates",
        block_milliseconds=100,
    )
    with pytest.raises(EventUpdatePublishError):
        failing.publish(event_id)

    cursor_redis = FakeSyncRedis(reads=[RedisError("read failed")])
    cursor_iterator = RedisEventUpdateBroker(
        cursor_redis, "updates", block_milliseconds=100  # type: ignore[arg-type]
    ).iter_event_ids("9-0")
    with pytest.raises(EventUpdateReadError):
        next(cursor_iterator)
    assert cursor_redis.read_requests == [{"updates": "9-0"}]


class FakeAsyncRedis:
    def __init__(self, result: object) -> None:
        self.result = result

    async def xadd(self, _stream: str, _fields: dict[str, str]) -> object:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def complete_immediate_coroutine(coroutine):  # type: ignore[no-untyped-def]
    with pytest.raises(StopIteration) as completed:
        coroutine.send(None)
    return completed.value.value


def test_async_event_notifier_covers_bytes_strings_and_errors() -> None:
    event_id = uuid4()
    byte_notifier = RedisAsyncEventUpdateNotifier(
        FakeAsyncRedis(b"1-0"), "updates"  # type: ignore[arg-type]
    )
    string_notifier = RedisAsyncEventUpdateNotifier(
        FakeAsyncRedis("2-0"), "updates"  # type: ignore[arg-type]
    )
    failing_notifier = RedisAsyncEventUpdateNotifier(
        FakeAsyncRedis(RedisError("failed")), "updates"  # type: ignore[arg-type]
    )

    assert complete_immediate_coroutine(byte_notifier.publish(event_id)) == "1-0"
    assert complete_immediate_coroutine(string_notifier.publish(event_id)) == "2-0"
    with pytest.raises(EventUpdatePublishError):
        failing_notifier.publish(event_id).send(None)


class FakeValueRedis:
    def __init__(self, value: object) -> None:
        self.value = value

    def get(self, _key: str) -> object:
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


def test_redis_live_frame_store_validates_empty_bytes_and_failures() -> None:
    camera_id = UUID(str(live_frame_payload()["camera_id"]))
    encoded = json.dumps(live_frame_payload()).encode()

    assert RedisLiveFrameStore(
        FakeValueRedis(None), "live"  # type: ignore[arg-type]
    ).get(camera_id) is None
    frame = RedisLiveFrameStore(
        FakeValueRedis(encoded), "live"  # type: ignore[arg-type]
    ).get(camera_id)
    assert frame is not None and frame.frame_sequence == 42

    for invalid in ("not-json", 123, RedisError("unavailable")):
        with pytest.raises(LiveFrameUnavailable):
            RedisLiveFrameStore(
                FakeValueRedis(invalid), "live"  # type: ignore[arg-type]
            ).get(camera_id)


def test_live_frame_validation_rejects_wrong_camera_and_invalid_payload() -> None:
    payload = live_frame_payload()
    camera_id = UUID(str(payload["camera_id"]))
    assert validate_live_frame(None, camera_id) is None
    frame = validate_live_frame(payload, camera_id)
    assert frame is not None
    assert validate_live_frame(frame, camera_id) is frame

    with pytest.raises(LiveFrameUnavailable):
        validate_live_frame(payload, uuid4())
    with pytest.raises(LiveFrameUnavailable):
        validate_live_frame({"schema_version": "bad"}, camera_id)


@pytest.mark.parametrize(
    "image_path",
    (
        "/absolute.jpg",
        "live\\frame.jpg",
        "C:/frame.jpg",
        "../frame.jpg",
        "~/frame.jpg",
        "live/frame.png",
    ),
)
def test_live_frame_image_path_rejects_each_unsafe_form(
    image_path: str,
) -> None:
    with pytest.raises(LiveFrameUnavailable):
        resolve_live_frame_image(Path("media-root"), image_path)


def test_live_frame_image_path_accepts_jpeg_and_detects_resolved_escape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    media_root = Path("media-root")
    assert resolve_live_frame_image(media_root, "live/frame.jpeg") == (
        media_root / "live" / "frame.jpeg"
    ).resolve()

    original_resolve = Path.resolve
    safe_root = Path("C:/safe-root")

    def escaped_resolve(path: Path, *args: object, **kwargs: object) -> Path:
        if path == media_root:
            return safe_root
        if path == safe_root / "live" / "frame.jpg":
            return Path("C:/outside/frame.jpg")
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", escaped_resolve)
    with pytest.raises(LiveFrameUnavailable):
        resolve_live_frame_image(media_root, "live/frame.jpg")


def invalid_object_payload(mutator):  # type: ignore[no-untyped-def]
    payload = live_frame_payload()
    tracked = payload["objects"][0]  # type: ignore[index]
    mutator(tracked)
    return payload


@pytest.mark.parametrize(
    "payload",
    (
        invalid_object_payload(lambda item: item.update(class_name="car")),
        invalid_object_payload(lambda item: item.update(bbox={"x1": 1})),
        invalid_object_payload(
            lambda item: item.update(bbox={"x1": -1, "y1": 0, "x2": 1, "y2": 1})
        ),
        invalid_object_payload(
            lambda item: item.update(bbox={"x1": 2, "y1": 0, "x2": 1, "y2": 1})
        ),
        invalid_object_payload(lambda item: item.update(foot_point={"x": 1})),
        invalid_object_payload(lambda item: item.update(foot_point={"x": -1, "y": 1})),
    ),
)
def test_live_frame_object_rejects_invalid_geometry_and_mapping(
    payload: dict[str, object]
) -> None:
    with pytest.raises(ValidationError):
        LiveFrameResponse.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "axis"),
    (("bbox", "x2"), ("bbox", "y2"), ("foot_point", "x"), ("foot_point", "y")),
)
def test_live_frame_rejects_every_out_of_bounds_coordinate(
    field: str, axis: str
) -> None:
    payload = live_frame_payload()
    tracked = payload["objects"][0]  # type: ignore[index]
    tracked[field][axis] = 5000  # type: ignore[index]
    with pytest.raises(ValidationError):
        LiveFrameResponse.model_validate(payload)


@pytest.mark.parametrize(
    "image_path",
    ("/frame.jpg", "live\\frame.jpg", "C:/frame.jpg", "../frame.jpg", "~/frame.jpg"),
)
def test_live_frame_schema_rejects_each_unsafe_image_path(image_path: str) -> None:
    payload = live_frame_payload()
    payload["image_path"] = image_path
    with pytest.raises(ValidationError):
        LiveFrameResponse.model_validate(payload)
