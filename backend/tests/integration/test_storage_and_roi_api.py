from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from redis.asyncio import Redis as AsyncRedis
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.behavior_ingestion import BehaviorIngestion
from fa26ai42_backend.event_ingestion import EventIngestionService, default_event_schema_path
from fa26ai42_backend.models import (
    AlertChannel,
    AlertDelivery,
    BehaviorHandlingTransition,
    BehaviorOccurrence,
    Camera,
    ConfigRevision,
    Event,
    EventEvidence,
    EventGroup,
    EventGroupHandlingOperation,
    EventHandlingTransition,
    EventTransition,
    Roi,
    User,
)
from fa26ai42_backend.redis_behaviors import RedisBehaviorConsumer
from fa26ai42_backend.redis_events import RedisEventConsumer, RedisEventPublisher
from fa26ai42_backend.settings import Settings
from fa26ai42_backend.storage_service import HISTORY_RESET_CUTOFF_REDIS_KEY
from tests.integration.legacy_alert_fixtures import stored_group_operation
from tests.integration.test_behavior_realtime_v3 import behavior_start
from tests.integration.test_dashboard_api import create_operator, login
from tests.integration.test_event_evidence import with_evidence
from tests.integration.test_event_groups import insert, occurrence, setup


def _bind_app_env(client, tmp_path: Path, test_redis_url: str, monkeypatch: pytest.MonkeyPatch) -> Path:
    from redis import Redis as SyncRedis

    media_root = tmp_path / "media"
    media_root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Settings, "redis_url", property(lambda _self: test_redis_url))
    client.app.state.settings = client.app.state.settings.model_copy(update={"media_root": media_root})
    old_redis = client.app.state.live_redis
    test_redis = SyncRedis.from_url(test_redis_url, decode_responses=True, protocol=2)
    client.app.state.live_redis = test_redis
    client.app.state.media_rpc_client._redis = test_redis  # noqa: SLF001
    client.app.state.media_rpc_client._media_root = media_root  # noqa: SLF001
    old_redis.close()
    return media_root


@pytest.mark.integration
def test_storage_rbac_ui_flags_cleanup_manual_delete_and_delete_all(
    client,
    session_factory: sessionmaker[Session],
    test_redis_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    media_root = _bind_app_env(client, tmp_path, test_redis_url, monkeypatch)
    client.app.state.live_redis.flushdb()
    admin_headers = setup(client, session_factory)
    create_operator(session_factory)
    user_headers = login(client, "operator")

    # Non-admin denied on all admin storage routes; ui-flags always false for user
    assert client.get("/api/v1/storage/ui-flags", headers=user_headers).json() == {"delete_all_enabled": False}
    assert client.get("/api/v1/storage/stats", headers=user_headers).status_code == 403
    assert client.patch("/api/v1/storage/settings", headers=user_headers, json={"delete_all_enabled": True}).status_code == 403
    assert client.post("/api/v1/storage/cleanup", headers=user_headers, json={"mode": "orphans"}).status_code == 403
    assert client.delete(f"/api/v1/storage/media/security_event/{uuid4()}", headers=user_headers).status_code == 403
    assert client.post("/api/v1/storage/delete-all", headers=user_headers, json={"password": "operator-password"}).status_code == 403

    # Default Delete All flag is OFF; delete-all must fail with 409 even with valid admin password
    assert client.get("/api/v1/storage/ui-flags", headers=admin_headers).json() == {"delete_all_enabled": False}
    disabled_attempt = client.post(
        "/api/v1/storage/delete-all",
        headers=admin_headers,
        json={"password": "password-123"},
    )
    assert disabled_attempt.status_code == 409

    # Create active event + closed grouped events (with evidence + deliveries) + closed behavior
    old_base = datetime.now(UTC) - timedelta(hours=1)
    active_ev = occurrence(1, base=old_base)
    active_ev["lifecycle"] = "start"
    active_ev["timestamps"]["ended_at"] = None

    closed_1 = with_evidence(occurrence(2, base=old_base))
    closed_1["media"] = {
        "snapshot_path": f"events/{closed_1['event_id']}/snapshot.jpg",
        "clip_path": f"events/{closed_1['event_id']}/clip.mp4",
    }
    closed_1_end = deepcopy(closed_1)
    closed_1_end["lifecycle"] = "end"
    closed_1_end["timestamps"]["last_observed_at"] = (old_base + timedelta(seconds=10)).isoformat()
    closed_1_end["timestamps"]["ended_at"] = (old_base + timedelta(seconds=10)).isoformat()
    del closed_1_end["attributes"]["evidence"]

    closed_2 = occurrence(3, base=old_base)
    closed_2["media"] = {
        "snapshot_path": f"events/{closed_2['event_id']}/snapshot.jpg",
        "clip_path": f"events/{closed_2['event_id']}/clip.mp4",
    }
    closed_2_end = deepcopy(closed_2)
    closed_2_end["lifecycle"] = "end"
    closed_2_end["timestamps"]["last_observed_at"] = (old_base + timedelta(seconds=12)).isoformat()
    closed_2_end["timestamps"]["ended_at"] = (old_base + timedelta(seconds=12)).isoformat()

    insert(session_factory, active_ev, closed_1, closed_1_end, closed_2, closed_2_end)

    beh_start = behavior_start()
    beh_end = {
        **beh_start,
        "lifecycle": "end",
        "sequence": 2,
        "last_observed_at": (datetime.now(UTC) + timedelta(seconds=2)).isoformat(),
        "ended_at": (datetime.now(UTC) + timedelta(seconds=2)).isoformat(),
        "end_reason": "person_left",
        "media": {
            "snapshot_path": f"behaviors/{beh_start['occurrence_id']}/snapshot.jpg",
            "clip_path": f"behaviors/{beh_start['occurrence_id']}/clip.mp4",
        },
    }
    with session_factory.begin() as session:
        BehaviorIngestion().ingest(session, beh_start)
        BehaviorIngestion().ingest(session, beh_end)

    group_id = client.get("/api/v1/events/groups", headers=admin_headers).json()["items"][0]["group_id"]
    stored_group_operation(session_factory, group_id)

    # Seed disk files including protected folders + orphan folder older than grace window
    ev1_id = closed_1["event_id"]
    beh_id = beh_start["occurrence_id"]
    orphan_id = str(uuid4())
    for rel, size in [
        (f"events/{ev1_id}/clip.mp4", 4096),
        (f"events/{ev1_id}/snapshot.jpg", 1024),
        (f"events/{orphan_id}/clip.mp4", 2048),
        (f"behaviors/{beh_id}/clip.mp4", 3072),
        (f"behaviors/{beh_id}/snapshot.jpg", 512),
        ("bussiness-test/sample.mp4", 9999),
        ("samples/golden.jpg", 777),
    ]:
        target = media_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"M" * size)

    old_ts = datetime.now(UTC).timestamp() - 600
    os.utime(media_root / "events" / orphan_id, (old_ts, old_ts))

    stats = client.get("/api/v1/storage/stats", headers=admin_headers).json()
    assert stats["storage"]["orphan_directories_count"] == 1
    assert stats["storage"]["orphan_bytes"] == 2048
    assert stats["database"]["events"] == 3
    assert stats["database"]["behavior_occurrences"] == 1
    assert any(item["subject_id"] == beh_id and item["size_bytes"] == 3584 for item in stats["recent_items"])

    # Dry-run vs apply orphan cleanup
    dry_orphans = client.post("/api/v1/storage/cleanup", headers=admin_headers, json={"mode": "orphans", "dry_run": True}).json()
    assert dry_orphans["dry_run"] is True and dry_orphans["freed_bytes"] == 2048
    assert (media_root / "events" / orphan_id / "clip.mp4").is_file()

    real_orphans = client.post("/api/v1/storage/cleanup", headers=admin_headers, json={"mode": "orphans", "dry_run": False}).json()
    assert real_orphans["freed_bytes"] == 2048
    assert not (media_root / "events" / orphan_id).exists()

    # Manual single media deletion: active event rejected 409, closed behavior/event allowed
    assert (
        client.delete(f"/api/v1/storage/media/security_event/{active_ev['event_id']}", headers=admin_headers).status_code == 409
    )
    beh_del = client.delete(f"/api/v1/storage/media/behavior_occurrence/{beh_id}", headers=admin_headers).json()
    assert beh_del["deleted_files"] == 1 and beh_del["freed_bytes"] == 3072
    assert not (media_root / "behaviors" / beh_id / "clip.mp4").exists()
    assert (media_root / "behaviors" / beh_id / "snapshot.jpg").is_file()
    with session_factory() as session:
        beh_row = session.scalar(select(BehaviorOccurrence).where(BehaviorOccurrence.occurrence_id == UUID(beh_id)))
        assert beh_row is not None and beh_row.clip_path is None and beh_row.snapshot_path is not None

    # Manual wipe_videos validates password and skips active events + protected dirs
    assert (
        client.post(
            "/api/v1/storage/cleanup",
            headers=admin_headers,
            json={"mode": "wipe_videos", "dry_run": False, "password": "wrong"},
        ).status_code
        == 401
    )
    wipe_res = client.post(
        "/api/v1/storage/cleanup",
        headers=admin_headers,
        json={"mode": "wipe_videos", "dry_run": False, "password": "password-123"},
    ).json()
    assert wipe_res["freed_bytes"] == 4096
    assert not (media_root / "events" / ev1_id / "clip.mp4").exists()
    assert (media_root / "events" / ev1_id / "snapshot.jpg").is_file()
    assert (media_root / "bussiness-test" / "sample.mp4").is_file()

    # Toggle Delete All ON in settings; user ui-flags must STILL return false, admin returns true
    patched = client.patch("/api/v1/storage/settings", headers=admin_headers, json={"delete_all_enabled": True}).json()
    assert patched["delete_all_enabled"] is True
    assert client.get("/api/v1/storage/ui-flags", headers=admin_headers).json() == {"delete_all_enabled": True}
    assert client.get("/api/v1/storage/ui-flags", headers=user_headers).json() == {"delete_all_enabled": False}

    # Wrong admin password on delete-all returns 401 without wiping DB
    bad_pw = client.post(
        "/api/v1/storage/delete-all",
        headers=admin_headers,
        json={"password": "wrong-password"},
    )
    assert bad_pw.status_code == 401

    # Valid admin password wipes all 9 history tables & media while keeping protected tables and folders
    wiped = client.post(
        "/api/v1/storage/delete-all",
        headers=admin_headers,
        json={"password": "password-123"},
    )
    assert wiped.status_code == 200
    body = wiped.json()
    assert body["deleted_events"] == 3
    assert body["deleted_event_groups"] >= 1
    assert body["deleted_behavior_occurrences"] == 1
    assert (media_root / "bussiness-test" / "sample.mp4").is_file()
    assert (media_root / "samples" / "golden.jpg").is_file()
    assert list((media_root / "events").iterdir()) == []
    assert list((media_root / "behaviors").iterdir()) == []

    with session_factory() as session:
        for model in (
            Event,
            EventGroup,
            EventTransition,
            EventHandlingTransition,
            EventEvidence,
            EventGroupHandlingOperation,
            BehaviorOccurrence,
            BehaviorHandlingTransition,
            AlertDelivery,
        ):
            assert session.scalar(select(func.count()).select_from(model)) == 0
        assert (session.scalar(select(func.count()).select_from(Camera)) or 0) >= 1
        assert (session.scalar(select(func.count()).select_from(Roi)) or 0) >= 1
        assert (session.scalar(select(func.count()).select_from(User)) or 0) >= 2
        assert (session.scalar(select(func.count()).select_from(AlertChannel)) or 0) >= 0


@pytest.mark.integration
def test_annotated_roi_clip_download_for_event_and_behavior(
    client,
    session_factory: sessionmaker[Session],
    test_redis_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    media_root = _bind_app_env(client, tmp_path, test_redis_url, monkeypatch)
    headers = setup(client, session_factory)

    ev = occurrence(1, base=datetime.now(UTC) - timedelta(seconds=30))
    ev["media"] = {
        "snapshot_path": f"events/{ev['event_id']}/snapshot.jpg",
        "clip_path": f"events/{ev['event_id']}/clip.mp4",
    }
    insert(session_factory, ev)
    beh = behavior_start()
    with session_factory.begin() as session:
        BehaviorIngestion().ingest(session, beh)

    raw_ev_clip = media_root / ev["media"]["clip_path"]
    raw_ev_clip.parent.mkdir(parents=True, exist_ok=True)
    raw_ev_clip.write_bytes(b"RAW-EVENT-MP4")

    beh_clip_rel = f"behaviors/{beh['occurrence_id']}/clip.mp4"
    with session_factory.begin() as session:
        row = session.scalar(select(BehaviorOccurrence).where(BehaviorOccurrence.occurrence_id == UUID(beh["occurrence_id"])))
        assert row is not None
        row.clip_path = beh_clip_rel
    (media_root / beh_clip_rel).parent.mkdir(parents=True, exist_ok=True)
    (media_root / beh_clip_rel).write_bytes(b"RAW-BEHAVIOR-MP4")

    calls: list[tuple[str, dict]] = []

    class _MockRpc:
        def call(self, action: str, payload: dict, *, timeout: int = 15) -> dict:
            del timeout
            calls.append((action, payload))
            rel = f"_roi_clips_cache/{payload['subject_type']}/{payload['subject_id']}_test.mp4"
            out = media_root / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"ROI-RENDERED-MP4")
            return {"ok": True, "relative_path": rel}

    client.app.state.media_rpc_client = _MockRpc()

    # Original clip unaffected
    assert client.get(f"/api/v1/events/{ev['event_id']}/clip", headers=headers).content == b"RAW-EVENT-MP4"
    # Annotated event clip calls export_roi_clip with highlighted ROI
    res_ev = client.get(f"/api/v1/events/{ev['event_id']}/clip", params={"annotated": "roi"}, headers=headers)
    assert res_ev.status_code == 200 and res_ev.content == b"ROI-RENDERED-MP4"
    assert calls[0][0] == "export_roi_clip"
    assert calls[0][1]["highlight_roi_id"] == ev["roi_id"]
    assert len(calls[0][1]["rois"]) >= 1

    # Annotated camera-wide behavior clip draws all enabled ROIs with highlight_roi_id = None
    res_beh = client.get(
        f"/api/v1/behavior-occurrences/{beh['occurrence_id']}/media/clip",
        params={"annotated": "roi"},
        headers=headers,
    )
    assert res_beh.status_code == 200 and res_beh.content == b"ROI-RENDERED-MP4"
    assert calls[1][1]["highlight_roi_id"] is None

    # System full-frame ROIs must never be forwarded to clip ROI annotation
    with session_factory.begin() as session:
        cam_id = session.scalar(select(Camera.id).where(Camera.public_id == UUID(ev["camera_id"])))
        session.add(
            Roi(
                camera_id=cam_id,
                name="__system__:full_frame:intrusion",
                rule_type="intrusion",
                system_rule="intrusion",
                polygon=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
                coordinate_space={"width": 1, "height": 1, "mode": "normalized"},
                groups_watched=["people"],
                groups_forbidden=[],
                enabled=True,
                revision=1,
            )
        )
    res_beh_after = client.get(
        f"/api/v1/behavior-occurrences/{beh['occurrence_id']}/media/clip",
        params={"annotated": "roi"},
        headers=headers,
    )
    assert res_beh_after.status_code == 200
    assert all(not r["name"].startswith("__system__:") for r in calls[2][1]["rois"])


@pytest.mark.integration
async def test_consumers_ack_and_discard_stale_messages_after_delete_all_cutoff(
    test_redis_url: str,
    session_factory: sessionmaker[Session],
) -> None:
    from tests.integration.test_event_ingestion import read_example, seed_contract_references

    seed_contract_references(session_factory)
    suffix = uuid4().hex
    stream = f"cutoff-stream-{suffix}"
    group = f"cutoff-group-{suffix}"
    redis = AsyncRedis.from_url(test_redis_url, decode_responses=True, protocol=2)
    publisher = RedisEventPublisher(redis, stream)
    ev_consumer = RedisEventConsumer(
        redis,
        stream=stream,
        group=group,
        consumer_name="cutoff-ev",
        session_factory=session_factory,
        ingestion=EventIngestionService(default_event_schema_path()),
    )
    beh_consumer = RedisBehaviorConsumer(redis, stream, group, "cutoff-beh", session_factory)

    try:
        cutoff = datetime.now(UTC)
        await redis.set(HISTORY_RESET_CUTOFF_REDIS_KEY, cutoff.isoformat())

        stale_ev = read_example("event-start-v1.json")
        stale_ev["lifecycle"] = "update"
        stale_ev["timestamps"]["started_at"] = (cutoff - timedelta(seconds=30)).isoformat()
        stale_ev["timestamps"]["last_observed_at"] = (cutoff - timedelta(seconds=10)).isoformat()
        await publisher.publish(stale_ev)
        ev_res = await ev_consumer.consume_once(block_ms=10)
        assert ev_res.acknowledged == 1 and ev_res.failed == 0

        await redis.xgroup_create(beh_consumer.stream, beh_consumer.group, id="0", mkstream=True)
        stale_beh = behavior_start()
        stale_beh["lifecycle"] = "update"
        stale_beh["sequence"] = 2
        stale_beh["present_since"] = (cutoff - timedelta(seconds=90)).isoformat()
        stale_beh["started_at"] = (cutoff - timedelta(seconds=20)).isoformat()
        stale_beh["last_observed_at"] = (cutoff - timedelta(seconds=5)).isoformat()
        msg_id = await redis.xadd(beh_consumer.stream, {"payload": __import__("json").dumps(stale_beh)})
        await beh_consumer._accept(msg_id, {"payload": __import__("json").dumps(stale_beh)})  # noqa: SLF001
        pending = await redis.xpending(beh_consumer.stream, beh_consumer.group)
        assert pending["pending"] == 0
        assert await redis.xlen(f"{beh_consumer.stream}:rejected") == 0

        with session_factory() as session:
            assert session.scalar(select(func.count()).select_from(Event)) == 0
            assert session.scalar(select(func.count()).select_from(BehaviorOccurrence)) == 0

        # Fresh start after cutoff is ingested normally
        fresh_beh = behavior_start()
        fresh_beh["present_since"] = (cutoff + timedelta(seconds=5)).isoformat()
        fresh_beh["started_at"] = (cutoff + timedelta(seconds=10)).isoformat()
        fresh_beh["last_observed_at"] = (cutoff + timedelta(seconds=10)).isoformat()
        fresh_beh["observed_duration_ms"] = 5000
        fresh_id = await redis.xadd(beh_consumer.stream, {"payload": __import__("json").dumps(fresh_beh)})
        await beh_consumer._accept(fresh_id, {"payload": __import__("json").dumps(fresh_beh)})  # noqa: SLF001
        with session_factory() as session:
            assert session.scalar(select(func.count()).select_from(BehaviorOccurrence)) == 1
    finally:
        await redis.aclose()
