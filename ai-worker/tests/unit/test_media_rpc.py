from __future__ import annotations

import json
from pathlib import Path
from threading import Event
from uuid import uuid4

import cv2
import numpy as np

from app.camera_fleet import CameraFleet
from app.media.media_rpc import MEDIA_RPC_QUEUE, handle_media_rpc_payload, poll_media_rpc_once
from app.media.roi_clip_exporter import _roi_cache_key
from app.media import browser_clip_writer as writer_module
from tests.unit.test_roi_clip_exporter import _install_fake_ffmpeg_writer, _write_test_source_clip

REPO_ROOT = Path(__file__).resolve().parents[3]


class _FakeRedis:
    def __init__(self, queued: list[tuple[str, str]] | None = None):
        self.queued = list(queued or [])
        self.pushed: list[tuple[str, str]] = []
        self.expiries: list[tuple[str, int]] = []

    def blpop(self, key: str, timeout: int = 2):
        assert key == MEDIA_RPC_QUEUE
        if not self.queued:
            return None
        return self.queued.pop(0)

    def rpush(self, key: str, value: str):
        self.pushed.append((key, value))

    def expire(self, key: str, ttl: int):
        self.expiries.append((key, ttl))


def test_handle_media_rpc_payload_covers_all_actions_and_errors(tmp_path: Path, monkeypatch):
    media_root = tmp_path / "media"
    eid = str(uuid4())
    _write_test_source_clip(media_root / "events" / eid / "clip.mp4")
    (media_root / "bussiness-test").mkdir(parents=True, exist_ok=True)
    (media_root / "bussiness-test" / "keep.mp4").write_bytes(b"protected")

    assert handle_media_rpc_payload("{bad-json", media_root=media_root, root=REPO_ROOT)[1]["error"] == "invalid_request"
    _, unknown = handle_media_rpc_payload(
        json.dumps({"reply_key": "r1", "action": "noop"}),
        media_root=media_root,
        root=REPO_ROOT,
    )
    assert unknown == {"ok": False, "error": "unknown_action"}

    _, missing_clip = handle_media_rpc_payload(
        json.dumps(
            {
                "reply_key": "r2",
                "action": "export_roi_clip",
                "source_rel_path": f"events/{uuid4()}/clip.mp4",
                "subject_type": "security_event",
                "subject_id": eid,
                "rois": [],
            }
        ),
        media_root=media_root,
        root=REPO_ROOT,
    )
    assert missing_clip["ok"] is False and missing_clip["error"] == "not_found"

    _install_fake_ffmpeg_writer(monkeypatch)
    _, exported = handle_media_rpc_payload(
        json.dumps(
            {
                "reply_key": "r3",
                "action": "export_roi_clip",
                "source_rel_path": f"events/{eid}/clip.mp4",
                "subject_type": "security_event",
                "subject_id": eid,
                "rois": [],
            }
        ),
        media_root=media_root,
        root=REPO_ROOT,
    )
    assert exported["ok"] is True
    assert exported["relative_path"].startswith("_roi_clips_cache/security_event/")

    _, stats = handle_media_rpc_payload(
        json.dumps({"reply_key": "r4", "action": "stats", "known_event_ids": [eid], "known_behavior_ids": []}),
        media_root=media_root,
        root=REPO_ROOT,
    )
    assert stats["ok"] is True and stats["stats"]["total_clip_files"] == 1

    _, policy = handle_media_rpc_payload(
        json.dumps({"reply_key": "r5", "action": "write_policy", "patch": {"delete_all_enabled": True}}),
        media_root=media_root,
        root=REPO_ROOT,
    )
    assert policy["ok"] is True and policy["policy"]["delete_all_enabled"] is True

    _, listed = handle_media_rpc_payload(
        json.dumps({"reply_key": "r5b", "action": "list_media_sources", "limit": 50}),
        media_root=media_root,
        root=REPO_ROOT,
    )
    assert listed["ok"] is True and any(item["relative_path"] == "bussiness-test/keep.mp4" for item in listed["items"])
    _, checked = handle_media_rpc_payload(
        json.dumps({"reply_key": "r5c", "action": "check_media_source", "source_rel_path": "bussiness-test/keep.mp4"}),
        media_root=media_root,
        root=REPO_ROOT,
    )
    assert checked["ok"] is True and checked["exists"] is True
    _, missing_src = handle_media_rpc_payload(
        json.dumps({"reply_key": "r5d", "action": "check_media_source", "source_rel_path": "bussiness-test/missing.mp4"}),
        media_root=media_root,
        root=REPO_ROOT,
    )
    assert missing_src["ok"] is True and missing_src["exists"] is False

    _, single = handle_media_rpc_payload(
        json.dumps(
            {
                "reply_key": "r6",
                "action": "delete_single",
                "subject_type": "security_event",
                "subject_id": eid,
                "include_snapshots": True,
            }
        ),
        media_root=media_root,
        root=REPO_ROOT,
    )
    assert single["ok"] is True and single["deleted_directories"] == 1

    eid2 = str(uuid4())
    (media_root / "events" / eid2).mkdir(parents=True)
    (media_root / "events" / eid2 / "snapshot.jpg").write_bytes(b"img")
    _, cleaned = handle_media_rpc_payload(
        json.dumps(
            {
                "reply_key": "r7",
                "action": "cleanup",
                "orphan_event_ids": [eid2],
                "wipe_roi_cache": True,
            }
        ),
        media_root=media_root,
        root=REPO_ROOT,
    )
    assert cleaned["ok"] is True and cleaned["deleted_directories"] == 2
    assert not (media_root / "_roi_clips_cache" / "security_event").exists()

    reset_calls = []
    (media_root / "behaviors" / str(uuid4())).mkdir(parents=True)
    _, dry_wipe = handle_media_rpc_payload(
        json.dumps({"reply_key": "r8", "action": "reset_all_media", "dry_run": True}),
        media_root=media_root,
        root=REPO_ROOT,
        reset_sessions=lambda: reset_calls.append("called"),
    )
    assert dry_wipe["ok"] is True and dry_wipe["deleted_directories"] == 1
    assert reset_calls == []

    _, full_wipe = handle_media_rpc_payload(
        json.dumps({"reply_key": "r9", "action": "reset_all_media", "dry_run": False}),
        media_root=media_root,
        root=REPO_ROOT,
        reset_sessions=lambda: reset_calls.append("called"),
    )
    assert full_wipe["ok"] is True and full_wipe["deleted_directories"] == 1
    assert reset_calls == ["called"]
    assert (media_root / "bussiness-test" / "keep.mp4").is_file()


def test_poll_media_rpc_once_and_camera_fleet_reset_sessions(tmp_path: Path):
    media_root = tmp_path / "media"
    redis = _FakeRedis([(MEDIA_RPC_QUEUE, json.dumps({"reply_key": "reply:123", "action": "stats"}))])
    assert poll_media_rpc_once(redis, media_root=media_root, root=REPO_ROOT, timeout=1) is True
    assert redis.pushed[0][0] == "reply:123"
    assert json.loads(redis.pushed[0][1])["ok"] is True
    assert redis.expiries == [("reply:123", 120)]
    assert poll_media_rpc_once(redis, media_root=media_root, root=REPO_ROOT, timeout=1) is False

    started: list[str] = []
    stopped = Event()

    def process(camera, overrides, stop):
        started.append(camera["public_id"])
        stop.wait(timeout=2)
        stopped.set()

    fleet = CameraFleet(process)
    snap = {"cameras": [{"public_id": "cam-01", "rois": []}], "overrides": []}
    fleet.reconcile(snap)
    assert "cam-01" in fleet.jobs
    fleet.reset_sessions()
    assert stopped.is_set()
    assert fleet.jobs == {}

    fleet.reconcile(snap)
    assert "cam-01" in fleet.jobs
    fleet.reset_sessions()
    fleet.pool.shutdown(wait=True)
