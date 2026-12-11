from __future__ import annotations

import json
import os
from pathlib import Path
from uuid import uuid4

import pytest

from app.media.storage_ops import (
    apply_cleanup_plan,
    check_video_source,
    delete_single_media,
    list_video_sources,
    read_storage_policy,
    safe_relative_media_path,
    scan_media_stats,
    wipe_all_evidence_media,
    write_storage_policy,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_read_and_write_storage_policy_fallback_and_atomic_merge(tmp_path: Path):
    media_root = tmp_path / "media"
    policy = read_storage_policy(media_root, REPO_ROOT)
    assert policy["delete_all_enabled"] is False
    assert policy["clip_retention_days"] == 7

    policy_file = media_root / "config-snapshots" / "storage-policy.json"
    policy_file.parent.mkdir(parents=True, exist_ok=True)
    policy_file.write_text("{corrupt", encoding="utf-8")
    assert read_storage_policy(media_root, REPO_ROOT)["delete_all_enabled"] is False

    policy_file.write_text("[]", encoding="utf-8")
    assert read_storage_policy(media_root, REPO_ROOT)["delete_all_enabled"] is False

    updated = write_storage_policy(media_root, REPO_ROOT, {"delete_all_enabled": True, "clip_retention_days": 3})
    assert updated["delete_all_enabled"] is True
    assert updated["clip_retention_days"] == 3

    merged = write_storage_policy(media_root, REPO_ROOT, {"auto_cleanup_enabled": True})
    assert merged["delete_all_enabled"] is True
    assert merged["clip_retention_days"] == 3
    assert merged["auto_cleanup_enabled"] is True


@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        "events",
        "../events/123",
        "/events/123/clip.mp4",
        "events\\123\\clip.mp4",
        "C:events/123/clip.mp4",
        "~/events/123/clip.mp4",
        "bussiness-test/clip.mp4",
        "samples/demo.mp4",
        "config-snapshots/storage-policy.json",
        "live/cam01.jpg",
    ],
)
def test_safe_relative_media_path_rejects_unsafe_or_protected_paths(tmp_path: Path, bad_path: str):
    media_root = tmp_path / "media"
    media_root.mkdir(parents=True, exist_ok=True)
    with pytest.raises(ValueError):
        safe_relative_media_path(media_root, bad_path)


def test_safe_relative_media_path_allows_evidence_and_roi_cache(tmp_path: Path):
    media_root = tmp_path / "media"
    media_root.mkdir(parents=True, exist_ok=True)
    eid = str(uuid4())
    target = safe_relative_media_path(media_root, f"events/{eid}/clip.mp4")
    assert target == (media_root / "events" / eid / "clip.mp4").resolve()
    cache = safe_relative_media_path(media_root, f"_roi_clips_cache/security_event/{eid}_abc.mp4")
    assert cache == (media_root / "_roi_clips_cache" / "security_event" / f"{eid}_abc.mp4").resolve()


def test_scan_media_stats_tracks_sizes_and_respects_orphan_grace_window(tmp_path: Path):
    media_root = tmp_path / "media"
    known_ev = str(uuid4())
    orphan_old = str(uuid4())
    orphan_fresh = str(uuid4())
    orphan_beh = str(uuid4())

    for folder, name, size in [
        (media_root / "events" / known_ev, "clip.mp4", 100),
        (media_root / "events" / known_ev, "snapshot.jpg", 20),
        (media_root / "events" / orphan_old, "clip.mp4", 50),
        (media_root / "events" / orphan_fresh, "clip.mp4", 30),
        (media_root / "events" / "not-a-uuid", "misc.txt", 10),
        (media_root / "behaviors" / orphan_beh, "snapshot.jpg", 40),
        (media_root / "_roi_clips_cache" / "security_event", f"{known_ev}_k1.mp4", 25),
        (media_root / "bussiness-test", "sample.mp4", 999),
    ]:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(b"x" * size)

    now = 1_700_000_500.0
    os.utime(media_root / "events" / orphan_old, (now - 300, now - 300))
    os.utime(media_root / "behaviors" / orphan_beh, (now - 300, now - 300))
    os.utime(media_root / "events" / orphan_fresh, (now - 10, now - 10))

    stats = scan_media_stats(
        media_root,
        known_event_ids={known_ev},
        known_behavior_ids=set(),
        grace_seconds=120,
        now_ts=now,
    )
    assert stats["events_bytes"] == 210
    assert stats["behaviors_bytes"] == 40
    assert stats["roi_cache_bytes"] == 25
    assert stats["total_evidence_bytes"] == 275
    assert stats["total_clip_files"] == 3
    assert stats["total_snapshot_files"] == 2
    assert stats["orphan_event_ids"] == [orphan_old]
    assert stats["orphan_behavior_ids"] == [orphan_beh]
    assert stats["orphan_directories_count"] == 2
    assert stats["orphan_bytes"] == 90


def test_delete_single_media_handles_dry_run_snapshots_and_roi_cache(tmp_path: Path):
    media_root = tmp_path / "media"
    eid = str(uuid4())
    ev_dir = media_root / "events" / eid
    ev_dir.mkdir(parents=True)
    clip = ev_dir / "clip.mp4"
    snap = ev_dir / "snapshot.jpg"
    clip.write_bytes(b"video-data")
    snap.write_bytes(b"img-data")

    cache_dir = media_root / "_roi_clips_cache" / "security_event"
    cache_dir.mkdir(parents=True)
    cached = cache_dir / f"{eid}_hash1.mp4"
    other_cached = cache_dir / f"{uuid4()}_hash2.mp4"
    cached.write_bytes(b"cache")
    other_cached.write_bytes(b"keep")

    with pytest.raises(ValueError):
        delete_single_media(media_root, subject_type="invalid", subject_id=eid)
    with pytest.raises(ValueError):
        delete_single_media(media_root, subject_type="security_event", subject_id="not-uuid")

    dry = delete_single_media(media_root, subject_type="security_event", subject_id=eid, include_snapshots=False, dry_run=True)
    assert dry == {"deleted_files": 2, "deleted_directories": 0, "freed_bytes": 15}
    assert clip.is_file() and cached.is_file() and snap.is_file()

    real = delete_single_media(media_root, subject_type="security_event", subject_id=eid, include_snapshots=False, dry_run=False)
    assert real == {"deleted_files": 2, "deleted_directories": 0, "freed_bytes": 15}
    assert not clip.exists() and not cached.exists()
    assert snap.is_file() and other_cached.is_file()

    bid = str(uuid4())
    beh_dir = media_root / "behaviors" / bid
    beh_dir.mkdir(parents=True)
    (beh_dir / "snapshot.jpg").write_bytes(b"snap")
    (beh_dir / "clip.mp4").write_bytes(b"clip")
    full = delete_single_media(media_root, subject_type="behavior_occurrence", subject_id=bid, include_snapshots=True)
    assert full["deleted_directories"] == 1
    assert full["deleted_files"] == 2
    assert not beh_dir.exists()


def test_apply_cleanup_plan_and_wipe_all_preserve_protected_folders(tmp_path: Path):
    media_root = tmp_path / "media"
    ev_orphan = str(uuid4())
    ev_ttl_dir = str(uuid4())
    ev_ttl_file = str(uuid4())
    beh_orphan = str(uuid4())

    (media_root / "events" / ev_orphan).mkdir(parents=True)
    (media_root / "events" / ev_orphan / "clip.mp4").write_bytes(b"aaaa")
    (media_root / "events" / ev_ttl_dir).mkdir(parents=True)
    (media_root / "events" / ev_ttl_dir / "snapshot.jpg").write_bytes(b"bb")
    (media_root / "events" / ev_ttl_file).mkdir(parents=True)
    (media_root / "events" / ev_ttl_file / "clip.mp4").write_bytes(b"ccc")
    (media_root / "behaviors" / beh_orphan).mkdir(parents=True)
    (media_root / "behaviors" / beh_orphan / "clip.mp4").write_bytes(b"dddd")
    (media_root / "_roi_clips_cache" / "security_event").mkdir(parents=True)
    (media_root / "_roi_clips_cache" / "security_event" / f"{ev_ttl_file}_k.mp4").write_bytes(b"ee")

    protected_sample = media_root / "bussiness-test" / "keep.mp4"
    protected_sample.parent.mkdir(parents=True)
    protected_sample.write_bytes(b"protected")
    protected_samples = media_root / "samples" / "ref.jpg"
    protected_samples.parent.mkdir(parents=True)
    protected_samples.write_bytes(b"sample")
    protected_live = media_root / "live-v2" / "cam01.jpg"
    protected_live.parent.mkdir(parents=True)
    protected_live.write_bytes(b"live")

    plan = apply_cleanup_plan(
        media_root,
        dry_run=True,
        orphan_event_ids=[ev_orphan, "bad-id"],
        orphan_behavior_ids=[beh_orphan],
        delete_dirs=[("events", ev_ttl_dir), ("other", ev_ttl_dir)],
        delete_files=[f"events/{ev_ttl_file}/clip.mp4"],
        wipe_roi_cache=False,
    )
    assert plan["deleted_directories"] == 3
    assert plan["freed_bytes"] == 15
    assert (media_root / "events" / ev_orphan / "clip.mp4").is_file()

    real = apply_cleanup_plan(
        media_root,
        dry_run=False,
        orphan_event_ids=[ev_orphan],
        orphan_behavior_ids=[beh_orphan],
        delete_dirs=[("events", ev_ttl_dir)],
        delete_files=[f"events/{ev_ttl_file}/clip.mp4"],
        wipe_roi_cache=True,
    )
    assert real["deleted_directories"] >= 3
    assert not (media_root / "events" / ev_orphan).exists()
    assert not (media_root / "behaviors" / beh_orphan).exists()
    assert not (media_root / "events" / ev_ttl_file / "clip.mp4").exists()

    (media_root / "events" / str(uuid4()) / "snapshot.jpg").parent.mkdir(parents=True)
    (media_root / "events").joinpath(next((media_root / "events").iterdir()).name, "snapshot.jpg").write_bytes(b"123")
    wipe_res = wipe_all_evidence_media(media_root, dry_run=False)
    assert wipe_res["freed_bytes"] >= 3
    assert list((media_root / "events").iterdir()) == []
    assert protected_sample.read_bytes() == b"protected"
    assert protected_samples.read_bytes() == b"sample"
    assert protected_live.read_bytes() == b"live"


def test_list_video_sources_and_check_video_source(tmp_path: Path):
    media_root = tmp_path / "media"
    (media_root / "bussiness-test" / "xam-nhap").mkdir(parents=True)
    valid_clip = media_root / "bussiness-test" / "xam-nhap" / "179687_cam.mp4"
    valid_clip.write_bytes(b"mp4-bytes")
    (media_root / "bussiness-test" / "xam-nhap" / "clip.part.mp4").write_bytes(b"partial")
    (media_root / "samples").mkdir(parents=True)
    (media_root / "samples" / "demo.mp4").write_bytes(b"sample-bytes")
    (media_root / "events" / str(uuid4())).mkdir(parents=True)
    (media_root / "events").joinpath(next((media_root / "events").iterdir()).name, "clip.mp4").write_bytes(b"ev")
    (media_root / "behaviors" / str(uuid4())).mkdir(parents=True)
    (media_root / "behaviors").joinpath(next((media_root / "behaviors").iterdir()).name, "clip.mp4").write_bytes(b"beh")
    (media_root / "live" / "cam").mkdir(parents=True)
    (media_root / "live" / "cam" / "latest.jpg").write_bytes(b"jpg")

    items = list_video_sources(media_root)
    assert [item["relative_path"] for item in items] == [
        "bussiness-test/xam-nhap/179687_cam.mp4",
        "samples/demo.mp4",
    ]
    assert items[0]["size_bytes"] == 9
    assert items[0]["directory"] == "bussiness-test/xam-nhap"

    hit = check_video_source(media_root, "bussiness-test/xam-nhap/179687_cam.mp4")
    assert hit == {
        "exists": True,
        "invalid": False,
        "relative_path": "bussiness-test/xam-nhap/179687_cam.mp4",
        "size_bytes": 9,
    }
    assert check_video_source(media_root, "bussiness-test/missing.mp4")["exists"] is False
    bad = check_video_source(media_root, "D:\\bad\\path.mp4")
    assert bad["exists"] is False and bad["invalid"] is True
