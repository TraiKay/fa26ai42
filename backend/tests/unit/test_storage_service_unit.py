from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError, TimeoutError as RedisTimeoutError

from fa26ai42_backend.schemas import CameraCreate
from fa26ai42_backend.storage_service import (
    MEDIA_RPC_QUEUE,
    RedisMediaRpcClient,
    StorageCleanupRequest,
    StorageSettingsPatch,
    _local_check_video_source,
    _local_list_video_sources,
    load_storage_defaults,
    payload_at_or_before_cutoff,
    read_storage_policy,
    safe_relative_media_path,
    verify_camera_media_source_exists,
)


class _FakeRpcRedis:
    def __init__(self, *, reply: dict | None = None, raise_error: bool = False):
        self.reply = reply
        self.raise_error = raise_error
        self.requests: list[tuple[str, str]] = []
        self.store: dict[str, str] = {}

    def get(self, key: str):
        return self.store.get(key)

    def set(self, key: str, value: str, **_):
        self.store[key] = value

    def rpush(self, queue: str, payload: str):
        assert queue == MEDIA_RPC_QUEUE
        self.requests.append((queue, payload))

    def blpop(self, reply_key: str, timeout: int = 15):
        del timeout
        if self.raise_error:
            raise RedisConnectionError("redis down")
        if self.reply is None:
            return None
        return (reply_key, json.dumps(self.reply))


def test_storage_defaults_policy_precedence_and_schemas(tmp_path: Path):
    defaults = load_storage_defaults()
    assert defaults["schema_version"] == "1.0.0"
    assert defaults["delete_all_enabled"] is False

    media_root = tmp_path / "media"
    redis = _FakeRpcRedis()
    redis.set("storage-policy-v1", json.dumps({"delete_all_enabled": True, "clip_retention_days": 9}))
    # Redis policy applies when JSON snapshot file does not exist yet
    from_redis = read_storage_policy(media_root, redis)  # type: ignore[arg-type]
    assert from_redis["delete_all_enabled"] is True
    assert from_redis["clip_retention_days"] == 9

    policy_file = media_root / "config-snapshots" / "storage-policy.json"
    policy_file.parent.mkdir(parents=True)
    policy_file.write_text(json.dumps({"delete_all_enabled": False, "clip_retention_days": 5}), encoding="utf-8")
    from_file = read_storage_policy(media_root, redis)  # type: ignore[arg-type]
    assert from_file["delete_all_enabled"] is False
    assert from_file["clip_retention_days"] == 5

    with pytest.raises(ValidationError):
        StorageSettingsPatch(delete_all_enabled=True, unknown_key=1)  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        StorageCleanupRequest(mode="invalid_mode")  # type: ignore[arg-type]


def test_safe_relative_media_path_and_cutoff_matching(tmp_path: Path):
    media_root = tmp_path / "media"
    media_root.mkdir(parents=True)
    for bad in ("", "events", "../events/a/b", "/events/a/b", "bussiness-test/a.mp4", "samples/b.jpg"):
        with pytest.raises(ValueError):
            safe_relative_media_path(media_root, bad)

    valid = safe_relative_media_path(media_root, f"events/{uuid4()}/clip.mp4")
    assert valid.is_relative_to(media_root.resolve())

    cutoff = datetime(2026, 12, 10, 10, 0, 0, tzinfo=UTC)
    assert payload_at_or_before_cutoff(
        {"timestamps": {"started_at": (cutoff - timedelta(seconds=5)).isoformat()}},
        cutoff.isoformat(),
    ) is True
    assert payload_at_or_before_cutoff(
        {"started_at": cutoff.isoformat()},
        cutoff.isoformat().replace("+00:00", "Z").encode("utf-8"),
    ) is True
    assert payload_at_or_before_cutoff(
        {"timestamps": {"started_at": (cutoff + timedelta(seconds=1)).isoformat()}},
        cutoff.isoformat(),
    ) is False
    assert payload_at_or_before_cutoff({"started_at": "invalid"}, cutoff.isoformat()) is False
    assert payload_at_or_before_cutoff({"started_at": cutoff.isoformat()}, None) is False


def test_redis_media_rpc_client_handles_replies_errors_and_timeouts(tmp_path: Path):
    media_root = tmp_path / "media"
    media_root.mkdir(parents=True)

    ok_client = RedisMediaRpcClient(_FakeRpcRedis(reply={"ok": True, "relative_path": "_roi_clips_cache/a.mp4"}), media_root)  # type: ignore[arg-type]
    assert ok_client.call("export_roi_clip", {"source_rel_path": "events/1/clip.mp4"})["ok"] is True

    not_found_client = RedisMediaRpcClient(_FakeRpcRedis(reply={"ok": False, "error": "not_found"}), media_root)  # type: ignore[arg-type]
    with pytest.raises(HTTPException) as exc_404:
        not_found_client.call("export_roi_clip", {})
    assert exc_404.value.status_code == 404

    timeout_client = RedisMediaRpcClient(_FakeRpcRedis(reply=None), media_root)  # type: ignore[arg-type]
    with pytest.raises(HTTPException) as exc_503:
        timeout_client.call("stats", {})
    assert exc_503.value.status_code == 503

    down_client = RedisMediaRpcClient(_FakeRpcRedis(raise_error=True), media_root)  # type: ignore[arg-type]
    with pytest.raises(HTTPException) as exc_down:
        down_client.call("stats", {})
    assert exc_down.value.status_code == 503


class _TimeoutThenOkRedis(_FakeRpcRedis):
    def __init__(self, reply: dict):
        super().__init__(reply=reply)
        self.calls = 0

    def blpop(self, reply_key: str, timeout: int = 15):
        self.calls += 1
        assert timeout <= 2
        if self.calls == 1:
            raise RedisTimeoutError("socket slice elapsed")
        return (reply_key, json.dumps(self.reply))


def test_redis_media_rpc_client_retries_transient_blpop_socket_timeout(tmp_path: Path):
    media_root = tmp_path / "media"
    media_root.mkdir(parents=True)
    fake = _TimeoutThenOkRedis({"ok": True, "stats": {"events_bytes": 12}})
    client = RedisMediaRpcClient(fake, media_root)  # type: ignore[arg-type]
    res = client.call("stats", {}, timeout=10)
    assert res["ok"] is True
    assert fake.calls == 2


def test_camera_source_normalization_local_list_and_existence_guard(tmp_path: Path):
    cam = CameraCreate(name="Cam Backslash", source_type="file", source_uri=r"bussiness-test\xam-nhap\a.mp4")
    assert cam.source_uri == "bussiness-test/xam-nhap/a.mp4"
    for bad_uri in (r"D:\media\a.mp4", "C:/video.mp4", "/video.mp4", r"a\..\b.mp4"):
        with pytest.raises(ValidationError):
            CameraCreate(name="Bad", source_type="file", source_uri=bad_uri)

    media_root = tmp_path / "media"
    (media_root / "bussiness-test" / "xam-nhap").mkdir(parents=True)
    (media_root / "bussiness-test" / "xam-nhap" / "a.mp4").write_bytes(b"abc")
    (media_root / "events" / str(uuid4())).mkdir(parents=True)
    (media_root / "events").joinpath(next((media_root / "events").iterdir()).name, "c.mp4").write_bytes(b"123")

    listed = _local_list_video_sources(media_root)
    assert [i["relative_path"] for i in listed["items"]] == ["bussiness-test/xam-nhap/a.mp4"]
    assert _local_check_video_source(media_root, "bussiness-test/xam-nhap/a.mp4")["exists"] is True
    assert _local_check_video_source(media_root, "bussiness-test/missing.mp4")["exists"] is False
    assert _local_check_video_source(media_root, "../escape.mp4")["invalid"] is True

    # Verify offline RPC skips existence check when app_env != production, and enforces when production
    offline_rpc = RedisMediaRpcClient(_FakeRpcRedis(reply={"ok": True, "exists": False}), media_root)  # type: ignore[arg-type]
    verify_camera_media_source_exists(redis=None, rpc=offline_rpc, app_env="development", source_uri="bussiness-test/missing.mp4")
    with pytest.raises(HTTPException) as exc_missing:
        verify_camera_media_source_exists(redis=None, rpc=offline_rpc, app_env="production", source_uri="bussiness-test/missing.mp4")
    assert exc_missing.value.status_code == 422

