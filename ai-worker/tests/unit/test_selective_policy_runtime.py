from datetime import datetime, timezone
from itertools import count
import json
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest

from app import runtime
from app.camera_fleet import CameraFleet
from app.events.security_event_engine import EventFrame, SecurityEventEngine
from app.pipeline import AIPipeline
from app.policy_runtime import (
    PolicyMailbox,
    WORKER_STATUS_PREFIX,
    resolve_camera_policy,
)
from app.tracking.track_state_manager import PersonMotoRules, TrackStateManager
from app.video.source import FramePacket
from app.zones.zone_manager import Zone, ZoneManager


ROOT = Path(__file__).resolve().parents[3]


def _seed_configs(tmp_path: Path) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir(exist_ok=True)
    for name in ("ai.yaml", "events.yaml", "behaviors.yaml", "detection.yaml"):
        (cfg / name).write_bytes((ROOT / "config" / name).read_bytes())


def test_selective_rule_disable_keeps_session_other_behaviors_and_hashes(tmp_path, monkeypatch):
    _seed_configs(tmp_path)
    camera_id = str(uuid4())
    roi_intrusion = str(uuid4())
    roi_near = str(uuid4())

    def make_camera(roi_near_enabled=True):
        return {
            "public_id": camera_id,
            "source_type": "file",
            "source_uri": "fixture.mp4",
            "secret_ref": None,
            "rois": [
                {
                    "public_id": roi_intrusion,
                    "name": "Cổng",
                    "rule_type": "intrusion",
                    "system_rule": None,
                    "enabled": True,
                    "polygon": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
                    "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
                    "groups_watched": ["people"],
                    "groups_forbidden": [],
                    "rule_parameters": {},
                },
                {
                    "public_id": roi_near,
                    "name": "Toàn khung gần xe",
                    "rule_type": "behavior_only",
                    "system_rule": "person_near_moto",
                    "enabled": roi_near_enabled,
                    "polygon": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
                    "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
                    "groups_watched": [],
                    "groups_forbidden": [],
                    "rule_parameters": {},
                },
            ],
        }

    initial_overrides = [
        {
            "scope": "camera",
            "scope_public_id": camera_id,
            "config": {
                "behaviors": {
                    "presence": {"enabled": True, "threshold_seconds": 1},
                    "gathering": {"enabled": True, "threshold_seconds": 1, "motion_window_seconds": 1},
                    "tracking": {"recovery_seconds": 1.5, "recovery_distance_ratio": 0.04},
                },
                "detection": {
                    "intrusion": {"enabled": True, "mode": "selected_rois", "roi_ids": [roi_intrusion]},
                    "person_near_moto": {"enabled": True, "mode": "full_frame", "roi_ids": []},
                },
            },
        },
        {
            "scope": "roi",
            "scope_public_id": roi_near,
            "config": {
                "behaviors": {
                    "near_moto": {
                        "enabled": True,
                        "schedules": [{"days": [1], "start": "22:00", "end": "06:00"}],
                        "confirm_seconds": 1,
                        "parked_seconds": 1,
                    }
                }
            },
        },
    ]

    # Updated overrides turn OFF intrusion ONLY while keeping presence & gathering active.
    disabled_intrusion_overrides = [
        {
            "scope": "camera",
            "scope_public_id": camera_id,
            "config": {
                "behaviors": {
                    "presence": {"enabled": True, "threshold_seconds": 1},
                    "gathering": {"enabled": True, "threshold_seconds": 1, "motion_window_seconds": 1},
                    "tracking": {"recovery_seconds": 1.5, "recovery_distance_ratio": 0.04},
                },
                "detection": {
                    "intrusion": {"enabled": False, "mode": "selected_rois", "roi_ids": [roi_intrusion]},
                    "person_near_moto": {"enabled": True, "mode": "full_frame", "roi_ids": []},
                },
            },
        },
        initial_overrides[1],
    ]

    frame = np.zeros((200, 200, 3), dtype=np.uint8)
    # Stationary trio of people + one parked motorbike inside frame for ~5s at 2 FPS
    packets = [FramePacket(frame, i + 1, i * 0.5) for i in range(12)]
    packet_iter = iter(packets)
    mailbox = PolicyMailbox()

    def pipeline(config, _root, *, recovery):
        manager = TrackStateManager(
            class_names=config.class_names,
            class_groups=config.class_groups,
            class_vote_window=3,
            id_recovery_window_frames=3,
            id_recovery_iou_threshold=0.3,
            id_recovery_distance_pixels=20,
            person_moto_rules=PersonMotoRules(False, 80, 0.3, 2, 2),
            **recovery,
        )
        tracks = [
            SimpleNamespace(track_id=1, class_id=3, bbox=(80, 80, 100, 120), confidence=0.95),
            SimpleNamespace(track_id=2, class_id=3, bbox=(85, 80, 105, 120), confidence=0.95),
            SimpleNamespace(track_id=3, class_id=3, bbox=(90, 80, 110, 120), confidence=0.95),
            SimpleNamespace(track_id=4, class_id=0, bbox=(82, 95, 102, 125), confidence=0.95),
        ]
        return AIPipeline(
            SimpleNamespace(detect=lambda _: []),
            SimpleNamespace(update=lambda *_: tracks),
            manager,
            ZoneManager([]),
        )

    monday = datetime(2026, 11, 30, 16, 0, tzinfo=timezone.utc)  # 23:00 Asia/Saigon
    monkeypatch.setattr(runtime, "time", SimpleNamespace(time=monday.timestamp, monotonic=runtime.time.monotonic))
    monkeypatch.setattr(runtime, "build_pipeline", pipeline)

    delivered_count = [0]

    def read_next():
        pkt = next(packet_iter, None)
        if pkt is not None:
            delivered_count[0] += 1
            if delivered_count[0] == 7:
                # Disable intrusion mid-stream while presence/gathering/near_moto remain active.
                mailbox.put(make_camera(), disabled_intrusion_overrides)
        return pkt

    monkeypatch.setattr(
        runtime,
        "MP4VideoSource",
        lambda _: SimpleNamespace(read=read_next, close=lambda: None, fps=2),
    )
    publisher = runtime.LiveFramePublisher
    ticks = count()
    monkeypatch.setattr(
        runtime,
        "LiveFramePublisher",
        lambda *args, **kwargs: publisher(*args, clock=lambda: next(ticks) / 2, **kwargs),
    )
    for k, v in {
        "ENABLE_BEHAVIOR_TRACKING": "1",
        "ENABLE_BEHAVIOR_OUTPUT": "1",
        "VIDEO_ROOT": str(tmp_path),
        "MEDIA_ROOT": str(tmp_path / "media"),
        "REDIS_EVENT_STREAM": "test-events",
        "REDIS_LIVE_FRAME_PREFIX": "test-live",
    }.items():
        monkeypatch.setenv(k, v)

    security_events = []
    behavior_events = []
    redis_kv = {}

    class FakeRedis:
        def set(self, key, value, ex=None):
            redis_kv[key] = (json.loads(value), ex)

        def xadd(self, stream, fields):
            payload = json.loads(fields["payload"])
            if stream.endswith(":behavior-transition"):
                behavior_events.append(payload)
            else:
                security_events.append(payload)

    stop = Event()
    fake_redis = FakeRedis()
    assert runtime.run_camera(
        fake_redis, make_camera(), initial_overrides, stop, tmp_path, policy_mailbox=mailbox
    ) == "eof"

    # Security events: intrusion started for the 3 people, then ended with rule_disabled BEFORE EOF!
    intrusion_ends = [e for e in security_events if e["lifecycle"] == "end"]
    assert len(intrusion_ends) == 3
    assert all(e["attributes"]["end_reason"] == "rule_disabled" for e in intrusion_ends)
    assert all(e["event_type"] == "intrusion" for e in intrusion_ends)
    # Security events NEVER generated for behavior_only ROI!
    assert all(e["roi_id"] != roi_near for e in security_events)

    # Start and end of intrusion preserve exact initial snapshot hash & risk policy.
    intrusion_starts = {e["event_id"]: e for e in security_events if e["lifecycle"] == "start"}
    for end_evt in intrusion_ends:
        start_evt = intrusion_starts[end_evt["event_id"]]
        assert end_evt["attributes"]["config_snapshot_sha256"] == start_evt["attributes"]["config_snapshot_sha256"]
        assert end_evt["attributes"]["risk_policy"] == start_evt["attributes"]["risk_policy"]

    # Behavior occurrences (long_presence, gathering, person_near_moto) stayed in the SAME camera_session_id
    # and preserved their start config_checksum even after policy checksum changed on frame 7!
    sessions = {e["camera_session_id"] for e in behavior_events}
    assert len(sessions) == 1
    by_occurrence: dict[str, list[dict]] = {}
    for item in behavior_events:
        by_occurrence.setdefault(item["occurrence_id"], []).append(item)

    assert any(item["kind"] == "long_presence" for item in behavior_events)
    assert any(item["kind"] == "gathering" for item in behavior_events)
    assert any(item["kind"] == "person_near_moto" and item["roi_id"] == roi_near for item in behavior_events)
    for occ_id, transitions in by_occurrence.items():
        checksums = {t["config_checksum"] for t in transitions}
        assert len(checksums) == 1, f"Occurrence {occ_id} mutated config_checksum across policy reload"

    # Worker status ACK published with configured TTL=30 and final policy_checksum
    ack_payload, ack_ttl = redis_kv[f"{WORKER_STATUS_PREFIX}:{camera_id}"]
    expected_final = resolve_camera_policy(
        tmp_path, make_camera(), disabled_intrusion_overrides, enable_behavior_tracking=True
    )
    assert ack_ttl == 30
    assert ack_payload["status"] == "applied"
    assert ack_payload["applied_policy_checksum"] == expected_final.policy_checksum
    assert ack_payload["camera_session_id"] == next(iter(sessions))


def test_camera_fleet_hot_policy_avoids_restart_while_source_change_restarts():
    cam = {
        "public_id": "cam-1",
        "name": "CAM 01",
        "source_type": "file",
        "source_uri": "a.mp4",
        "secret_ref": None,
        "rois": [{"public_id": "roi-1", "enabled": True}],
    }
    received_mailboxes = []

    def process(camera, overrides, stop, *, policy_mailbox=None):
        received_mailboxes.append(policy_mailbox)
        stop.wait(5)
        return "eof"

    fleet = CameraFleet(process)
    fleet.enable_hot_policy()
    try:
        fleet.reconcile({"cameras": [cam], "overrides": []})
        job = fleet.jobs["cam-1"]
        assert len(received_mailboxes) == 1

        # Policy-only change: detection rule toggle -> pushed to mailbox, NO job.stop!
        fleet.reconcile({
            "cameras": [cam],
            "overrides": [{
                "scope": "camera",
                "scope_public_id": "cam-1",
                "config": {"detection": {"intrusion": {"enabled": False, "mode": "selected_rois", "roi_ids": []}}},
            }],
        })
        assert not job.stop.is_set()
        pending = job.mailbox.take()
        assert pending is not None

        # Source URI change -> hard restart!
        cam_changed = {**cam, "source_uri": "b.mp4"}
        fleet.reconcile({"cameras": [cam_changed], "overrides": []})
        assert job.stop.is_set()
        job.future.result(timeout=5)
    finally:
        fleet.close()


def test_security_engine_finish_uses_exact_timestamp_and_update_policy_pins_active_hash(tmp_path):
    cfg_data = json.loads((ROOT / "docs/contracts/examples/events-config-v3.json").read_text(encoding="utf-8"))
    cfg_data["timing"]["debounce_seconds"] = 0
    cfg_path = tmp_path / "events.json"
    cfg_path.write_text(json.dumps(cfg_data), encoding="utf-8")
    from app.config.events_config import load_events_config
    from app.events.security_event_engine import EventObservation

    events_cfg = load_events_config(cfg_path)
    zone = Zone(
        zone_id="roi-1",
        name="Cổng",
        rule_type="intrusion",
        polygon=((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)),
        groups_watched=frozenset({"people"}),
    )
    obs1 = EventObservation(zone, "s1:1", 3, "person", "people", 0.9, (10, 10, 20, 40), (15, 40), "person")
    obs2 = EventObservation(zone, "s1:2", 3, "person", "people", 0.9, (30, 10, 40, 40), (35, 40), "person")

    engine = SecurityEventEngine(events_cfg, configuration_checksum="a" * 64)
    start1 = engine.process_frame(EventFrame("cam", 100.0, (obs1,)))[0].payload
    assert start1["attributes"]["config_snapshot_sha256"] == "a" * 64

    # Policy changes while track 1 is still active -> track 2 gets new hash, track 1 keeps old hash!
    engine.update_policy(events_cfg, configuration_checksum="b" * 64)
    start2 = engine.process_frame(EventFrame("cam", 101.0, (obs1, obs2)))[0].payload
    assert start2["canonical_track_id"] == "s1:2"
    assert start2["attributes"]["config_snapshot_sha256"] == "b" * 64

    ended = engine.finish(102.5, end_reason="rule_disabled")
    assert len(ended) == 2
    by_track = {e.payload["canonical_track_id"]: e.payload for e in ended}
    assert by_track["s1:1"]["attributes"]["config_snapshot_sha256"] == "a" * 64
    assert by_track["s1:2"]["attributes"]["config_snapshot_sha256"] == "b" * 64
    assert all(p["attributes"]["end_reason"] == "rule_disabled" for p in by_track.values())
    assert all(p["timestamps"]["ended_at"] == "1970-01-01T00:01:42.500Z" for p in by_track.values())


def test_invalid_policy_update_keeps_existing_running_policy_and_emits_failed_ack(tmp_path, monkeypatch):
    _seed_configs(tmp_path)
    camera_id = str(uuid4())
    roi_id = str(uuid4())
    cam = {
        "public_id": camera_id,
        "source_type": "file",
        "source_uri": "fixture.mp4",
        "secret_ref": None,
        "rois": [
            {
                "public_id": roi_id,
                "name": "Cổng",
                "rule_type": "intrusion",
                "system_rule": None,
                "enabled": True,
                "polygon": [[0, 0], [1, 0], [1, 1], [0, 1]],
                "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
                "groups_watched": ["people"],
                "groups_forbidden": [],
                "rule_parameters": {},
            }
        ],
    }
    mailbox = PolicyMailbox()
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    packets = iter([FramePacket(frame, 1, 0.0), FramePacket(frame, 2, 1.5), FramePacket(frame, 3, 3.0)])
    delivered = [0]

    def next_pkt():
        pkt = next(packets, None)
        if pkt is not None:
            delivered[0] += 1
            if delivered[0] == 2:
                # Corrupt override (invalid mode) -> must reject whole policy and keep intrusion running!
                mailbox.put(
                    cam,
                    [
                        {
                            "scope": "camera",
                            "scope_public_id": camera_id,
                            "config": {"detection": {"intrusion": {"enabled": True, "mode": "bogus", "roi_ids": []}}},
                        }
                    ],
                )
        return pkt

    monkeypatch.setattr(runtime, "MP4VideoSource", lambda _: SimpleNamespace(read=next_pkt, close=lambda: None, fps=2))

    def pipeline(config, _root, *, recovery=None):
        mgr = TrackStateManager(
            class_names=config.class_names,
            class_groups=config.class_groups,
            class_vote_window=3,
            id_recovery_window_frames=3,
            id_recovery_iou_threshold=0.3,
            id_recovery_distance_pixels=20,
            person_moto_rules=PersonMotoRules(False, 80, 0.3, 2, 2),
        )
        tracks = [SimpleNamespace(track_id=1, class_id=3, bbox=(10, 10, 40, 60), confidence=0.95)]
        return AIPipeline(SimpleNamespace(detect=lambda _: []), SimpleNamespace(update=lambda *_: tracks), mgr, ZoneManager([]))

    monkeypatch.setattr(runtime, "build_pipeline", pipeline)
    for k, v in {
        "ENABLE_BEHAVIOR_TRACKING": "0",
        "VIDEO_ROOT": str(tmp_path),
        "MEDIA_ROOT": str(tmp_path / "media"),
        "REDIS_EVENT_STREAM": "test-events",
        "REDIS_LIVE_FRAME_PREFIX": "test-live",
    }.items():
        monkeypatch.setenv(k, v)

    statuses = []
    events = []

    class FakeRedis:
        def set(self, key, value, ex=None):
            if key.startswith(WORKER_STATUS_PREFIX):
                statuses.append(json.loads(value))

        def xadd(self, _stream, fields):
            events.append(json.loads(fields["payload"]))

    assert runtime.run_camera(FakeRedis(), cam, [], Event(), tmp_path, policy_mailbox=mailbox) == "eof"
    assert any(s["status"] == "failed" and s["error_code"] == "invalid_policy" for s in statuses)
    # Intrusion continued uninterrupted!
    assert [e["lifecycle"] for e in events] == ["start", "end"]
    assert events[-1]["attributes"]["end_reason"] == "condition_absent_after_grace"


def test_threshold_seconds_update_keeps_active_occurrences_and_applies_to_new_tracks(tmp_path, monkeypatch):
    _seed_configs(tmp_path)
    camera_id = str(uuid4())
    roi_intrusion = str(uuid4())

    camera = {
        "public_id": camera_id,
        "source_type": "file",
        "source_uri": "fixture.mp4",
        "secret_ref": None,
        "rois": [
            {
                "public_id": roi_intrusion,
                "name": "Cổng",
                "rule_type": "intrusion",
                "system_rule": None,
                "enabled": True,
                "polygon": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
                "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
                "groups_watched": ["people"],
                "groups_forbidden": [],
                "rule_parameters": {},
            }
        ],
    }

    def make_overrides(presence_threshold: float, gathering_threshold: float) -> list[dict]:
        return [
            {
                "scope": "camera",
                "scope_public_id": camera_id,
                "config": {
                    "behaviors": {
                        "presence": {"enabled": True, "threshold_seconds": presence_threshold},
                        "gathering": {"enabled": True, "threshold_seconds": gathering_threshold, "motion_window_seconds": 1},
                        "tracking": {"recovery_seconds": 1.5, "recovery_distance_ratio": 0.04},
                    },
                    "detection": {
                        "intrusion": {"enabled": True, "mode": "selected_rois", "roi_ids": [roi_intrusion]},
                    },
                },
            }
        ]

    initial_overrides = make_overrides(1.0, 1.0)
    higher_threshold_overrides = make_overrides(10.0, 10.0)
    frame = np.zeros((200, 200, 3), dtype=np.uint8)
    packets = [FramePacket(frame, i + 1, i * 0.5) for i in range(11)]
    packet_iter = iter(packets)
    mailbox = PolicyMailbox()
    frame_no = [0]

    base_tracks = [
        SimpleNamespace(track_id=1, class_id=3, bbox=(80, 80, 100, 120), confidence=0.95),
        SimpleNamespace(track_id=2, class_id=3, bbox=(85, 80, 105, 120), confidence=0.95),
        SimpleNamespace(track_id=3, class_id=3, bbox=(90, 80, 110, 120), confidence=0.95),
    ]
    newcomer = SimpleNamespace(track_id=10, class_id=3, bbox=(10, 10, 30, 50), confidence=0.95)

    def current_tracks():
        # Frame 7 onwards introduces track 10 under threshold=10.0 while 1..3 remain open
        return base_tracks + ([newcomer] if frame_no[0] >= 7 else [])

    def pipeline(config, _root, *, recovery):
        manager = TrackStateManager(
            class_names=config.class_names,
            class_groups=config.class_groups,
            class_vote_window=3,
            id_recovery_window_frames=3,
            id_recovery_iou_threshold=0.3,
            id_recovery_distance_pixels=20,
            person_moto_rules=PersonMotoRules(False, 80, 0.3, 2, 2),
            **recovery,
        )
        return AIPipeline(
            SimpleNamespace(detect=lambda _: []),
            SimpleNamespace(update=lambda *_: current_tracks()),
            manager,
            ZoneManager([]),
        )

    def read_next():
        pkt = next(packet_iter, None)
        if pkt is not None:
            frame_no[0] += 1
            if frame_no[0] == 7:
                mailbox.put(camera, higher_threshold_overrides)
        return pkt

    monkeypatch.setattr(runtime, "build_pipeline", pipeline)
    monkeypatch.setattr(
        runtime,
        "MP4VideoSource",
        lambda _: SimpleNamespace(read=read_next, close=lambda: None, fps=2),
    )
    for k, v in {
        "ENABLE_BEHAVIOR_TRACKING": "1",
        "ENABLE_BEHAVIOR_OUTPUT": "1",
        "VIDEO_ROOT": str(tmp_path),
        "MEDIA_ROOT": str(tmp_path / "media"),
        "REDIS_EVENT_STREAM": "test-events",
        "REDIS_LIVE_FRAME_PREFIX": "test-live",
    }.items():
        monkeypatch.setenv(k, v)

    behavior_events = []
    security_events = []
    live_frames = []
    redis_kv = {}

    class FakeRedis:
        def set(self, key, value, ex=None):
            if key.startswith(WORKER_STATUS_PREFIX):
                redis_kv[key] = json.loads(value)
            elif key.startswith("test-live"):
                live_frames.append(json.loads(value))

        def xadd(self, stream, fields):
            payload = json.loads(fields["payload"])
            if stream.endswith(":behavior-transition"):
                behavior_events.append(payload)
            else:
                security_events.append(payload)

    assert runtime.run_camera(
        FakeRedis(), camera, initial_overrides, Event(), tmp_path, policy_mailbox=mailbox
    ) == "eof"

    # Session stayed intact across policy update; intrusion continued normally until EOF grace (not rule_disabled)
    assert len({e["camera_session_id"] for e in behavior_events}) == 1
    assert any(e["lifecycle"] == "start" for e in security_events)
    assert all(e["end_reason"] == "source_ended" for e in behavior_events if e["lifecycle"] == "end")
    assert all(e["attributes"]["end_reason"] == "condition_absent_after_grace" for e in security_events if e["lifecycle"] == "end")

    # Existing gathering & long_presence occurrences remained visible AFTER frame 7 (not dropped by higher threshold=10s)
    last_frame_behaviors = live_frames[-1]["behaviors"]
    assert any(b["kind"] == "gathering" for b in last_frame_behaviors)
    assert any(
        b["kind"] == "long_presence" and any(t.endswith(":1") for t in b["person_track_ids"])
        for b in last_frame_behaviors
    )
    # Track 10 started at t=3.0s under threshold=10.0s, so it never crossed 10s
    assert not any(
        b["kind"] == "long_presence" and any(t.endswith(":10") for t in b.get("person_track_ids", []))
        for b in behavior_events
    )

    # Worker status ACK checksum matches updated policy checksum and differs from initial checksum
    initial_policy = resolve_camera_policy(tmp_path, camera, initial_overrides, enable_behavior_tracking=True)
    updated_policy = resolve_camera_policy(tmp_path, camera, higher_threshold_overrides, enable_behavior_tracking=True)
    ack = redis_kv[f"{WORKER_STATUS_PREFIX}:{camera_id}"]
    assert ack["status"] == "applied"
    assert ack["applied_policy_checksum"] == updated_policy.policy_checksum
    assert ack["applied_policy_checksum"] != initial_policy.policy_checksum


def test_policy_mailbox_checkout_latest_retains_latest_across_takes():
    mailbox = PolicyMailbox()
    initial_cam = {"public_id": "cam-1", "rois": []}
    initial_ovr = [{"scope": "camera", "scope_public_id": "cam-1", "config": {"behaviors": {"presence": {"enabled": True}}}}]
    assert mailbox.checkout_latest(initial_cam, initial_ovr) == (initial_cam, initial_ovr)

    updated_cam = {"public_id": "cam-1", "rois": [{"public_id": "roi-1"}]}
    updated_ovr = [{"scope": "camera", "scope_public_id": "cam-1", "config": {"behaviors": {"presence": {"enabled": False}}}}]
    mailbox.put(updated_cam, updated_ovr)
    taken = mailbox.take()
    assert taken == (updated_cam, updated_ovr)
    assert mailbox.take() is None

    checked_cam, checked_ovr = mailbox.checkout_latest(initial_cam, initial_ovr)
    assert checked_cam == updated_cam
    assert checked_ovr == updated_ovr
    assert mailbox.take() is None

    checked_ovr[0]["config"]["behaviors"]["presence"]["enabled"] = True
    _, checked_ovr_again = mailbox.checkout_latest(initial_cam, initial_ovr)
    assert checked_ovr_again[0]["config"]["behaviors"]["presence"]["enabled"] is False


def test_process_camera_mp4_loop_keeps_latest_mailbox_policy_across_eof(tmp_path, monkeypatch):
    _seed_configs(tmp_path)
    camera_id = str(uuid4())
    camera = {
        "public_id": camera_id,
        "source_type": "file",
        "source_uri": "fixture.mp4",
        "secret_ref": None,
        "rois": [],
    }

    def make_overrides(*, presence_enabled: bool) -> list[dict]:
        return [
            {
                "scope": "camera",
                "scope_public_id": camera_id,
                "config": {
                    "behaviors": {
                        "presence": {"enabled": presence_enabled, "threshold_seconds": 0.2},
                        "gathering": {"enabled": True, "threshold_seconds": 0.2, "motion_window_seconds": 0.2},
                        "tracking": {"recovery_seconds": 1.5, "recovery_distance_ratio": 0.04},
                    }
                },
            }
        ]

    initial_overrides = make_overrides(presence_enabled=True)
    disabled_overrides = make_overrides(presence_enabled=False)
    frame = np.zeros((200, 200, 3), dtype=np.uint8)
    pass_times = [0.0, 0.1, 0.2, 0.3, 0.45, 0.6, 0.75]

    base_tracks = [
        SimpleNamespace(track_id=1, class_id=3, bbox=(80, 80, 100, 120), confidence=0.95),
        SimpleNamespace(track_id=2, class_id=3, bbox=(85, 80, 105, 120), confidence=0.95),
        SimpleNamespace(track_id=3, class_id=3, bbox=(90, 80, 110, 120), confidence=0.95),
    ]

    def pipeline(config, _root, *, recovery):
        manager = TrackStateManager(
            class_names=config.class_names,
            class_groups=config.class_groups,
            class_vote_window=3,
            id_recovery_window_frames=3,
            id_recovery_iou_threshold=0.3,
            id_recovery_distance_pixels=20,
            person_moto_rules=PersonMotoRules(False, 80, 0.3, 2, 2),
            **recovery,
        )
        return AIPipeline(
            SimpleNamespace(detect=lambda _: []),
            SimpleNamespace(update=lambda *_: base_tracks),
            manager,
            ZoneManager([]),
        )

    mailbox = PolicyMailbox()
    stop = Event()
    passes_opened = [0]

    def open_source(_):
        pass_index = passes_opened[0]
        passes_opened[0] += 1
        idx = [0]

        def read_next():
            if idx[0] >= len(pass_times):
                if pass_index >= 1:
                    stop.set()
                return None
            i = idx[0]
            idx[0] += 1
            if pass_index == 0 and i == 4:
                mailbox.put(camera, disabled_overrides)
            return FramePacket(frame, i + 1, pass_times[i])

        return SimpleNamespace(read=read_next, close=lambda: None, fps=10.0)

    monkeypatch.setattr(runtime, "build_pipeline", pipeline)
    monkeypatch.setattr(runtime, "MP4VideoSource", open_source)
    for k, v in {
        "ENABLE_BEHAVIOR_TRACKING": "1",
        "ENABLE_BEHAVIOR_OUTPUT": "1",
        "SIMULATE_VIDEO_LOOP": "1",
        "VIDEO_ROOT": str(tmp_path),
        "MEDIA_ROOT": str(tmp_path / "media"),
        "REDIS_EVENT_STREAM": "test-events",
        "REDIS_LIVE_FRAME_PREFIX": "test-live",
    }.items():
        monkeypatch.setenv(k, v)

    behavior_events = []
    live_frames = []
    ack_history = []

    class FakeRedis:
        def set(self, key, value, ex=None):
            payload = json.loads(value)
            if key.startswith(WORKER_STATUS_PREFIX):
                ack_history.append(payload)
            elif key.startswith("test-live-v2:"):
                live_frames.append(payload)

        def xadd(self, stream, fields):
            if stream.endswith(":behavior-transition"):
                behavior_events.append(json.loads(fields["payload"]))

    outcome = runtime.process_camera(
        FakeRedis(), camera, initial_overrides, stop, tmp_path, policy_mailbox=mailbox
    )
    assert outcome in ("eof", "camera_stopped", "reload")
    assert passes_opened[0] == 2

    sessions = []
    for event in behavior_events:
        if event["camera_session_id"] not in sessions:
            sessions.append(event["camera_session_id"])
    assert len(sessions) == 2

    pass1_session, pass2_session = sessions
    pass1_long = [e for e in behavior_events if e["camera_session_id"] == pass1_session and e["kind"] == "long_presence"]
    pass2_long = [e for e in behavior_events if e["camera_session_id"] == pass2_session and e["kind"] == "long_presence"]
    pass2_gathering = [e for e in behavior_events if e["camera_session_id"] == pass2_session and e["kind"] == "gathering"]

    assert any(e["lifecycle"] == "start" for e in pass1_long)
    assert any(e["lifecycle"] == "end" and e["end_reason"] == "rule_disabled" for e in pass1_long)
    assert pass2_long == []
    assert any(e["lifecycle"] == "start" for e in pass2_gathering)

    pass2_live = [f for f in live_frames if f["camera_session_id"] == pass2_session]
    assert pass2_live
    assert all(b["kind"] != "long_presence" for f in pass2_live for b in f["behaviors"])

    expected_disabled = resolve_camera_policy(tmp_path, camera, disabled_overrides, enable_behavior_tracking=True)
    pass2_acks = [a for a in ack_history if a["camera_session_id"] == pass2_session]
    assert pass2_acks
    assert all(a["applied_policy_checksum"] == expected_disabled.policy_checksum for a in pass2_acks)


def test_run_camera_clears_live_frame_keys_when_stopped_and_tolerates_delete_error(tmp_path, monkeypatch):
    _seed_configs(tmp_path)
    camera_id = str(uuid4())
    camera = {
        "public_id": camera_id,
        "source_type": "file",
        "source_uri": "fixture.mp4",
        "secret_ref": None,
        "rois": [],
    }
    frame = np.zeros((32, 32, 3), dtype=np.uint8)

    def pipeline(config, _root, *, recovery):
        manager = TrackStateManager(
            class_names=config.class_names,
            class_groups=config.class_groups,
            class_vote_window=3,
            id_recovery_window_frames=3,
            id_recovery_iou_threshold=0.3,
            id_recovery_distance_pixels=20,
            person_moto_rules=PersonMotoRules(False, 80, 0.3, 2, 2),
            **(recovery or {}),
        )
        return AIPipeline(
            SimpleNamespace(detect=lambda _frame: []),
            SimpleNamespace(update=lambda *_args: ()),
            manager,
            ZoneManager([]),
        )

    stop = Event()

    def open_source(_):
        calls = [0]

        def read_next():
            if calls[0] == 0:
                calls[0] += 1
                return FramePacket(frame, 1, 0.0)
            stop.set()
            return None

        return SimpleNamespace(read=read_next, close=lambda: None, fps=10.0)

    monkeypatch.setattr(runtime, "build_pipeline", pipeline)
    monkeypatch.setattr(runtime, "MP4VideoSource", open_source)
    for k, v in {
        "ENABLE_BEHAVIOR_TRACKING": "1",
        "ENABLE_BEHAVIOR_OUTPUT": "1",
        "VIDEO_ROOT": str(tmp_path),
        "MEDIA_ROOT": str(tmp_path / "media"),
        "REDIS_EVENT_STREAM": "test-events",
        "REDIS_LIVE_FRAME_PREFIX": "test-live",
        "LIVE_FRAME_TTL_SECONDS": "30",
    }.items():
        monkeypatch.setenv(k, v)

    deleted_batches = []

    class FakeRedis:
        def __init__(self, fail_delete: bool = False) -> None:
            self.fail_delete = fail_delete
            self.set_calls = []

        def set(self, key, value, ex=None):
            self.set_calls.append((key, ex))
            return True

        def delete(self, *keys):
            if self.fail_delete:
                raise RuntimeError("redis temporarily unavailable")
            deleted_batches.append(keys)

    redis_ok = FakeRedis()
    outcome = runtime.run_camera(redis_ok, camera, [], stop, tmp_path)
    assert outcome == "reload"
    assert (f"test-live:{camera_id}", 30) in redis_ok.set_calls
    assert (f"test-live-v2:{camera_id}", 30) in redis_ok.set_calls
    assert deleted_batches == [(f"test-live:{camera_id}", f"test-live-v2:{camera_id}")]

    deleted_batches.clear()
    assert runtime.run_camera(FakeRedis(fail_delete=True), camera, [], Event() if False else stop, tmp_path) == "reload"

    def open_eof_source(_):
        calls = [0]

        def read_next():
            if calls[0] == 0:
                calls[0] += 1
                return FramePacket(frame, 1, 0.0)
            return None

        return SimpleNamespace(read=read_next, close=lambda: None, fps=10.0)

    monkeypatch.setattr(runtime, "MP4VideoSource", open_eof_source)
    assert runtime.run_camera(redis_ok, camera, [], Event(), tmp_path) == "eof"
    assert deleted_batches == []





def test_resolve_camera_policy_near_moto_always_on_matches_canonical_checksum(tmp_path):
    _seed_configs(tmp_path)

    cam_id = "cam-near"
    roi_id = "roi-near"
    sys_roi = "roi-sys-near"
    camera = {
        "public_id": cam_id,
        "name": "CAM NEAR",
        "source_type": "file",
        "source_uri": "a.mp4",
        "rois": [
            {
                "public_id": roi_id,
                "name": "Bãi xe",
                "rule_type": "behavior_only",
                "system_rule": None,
                "enabled": True,
                "polygon": [[0, 0], [100, 0], [100, 100], [0, 100]],
                "coordinate_space": {"mode": "pixel", "width": 640, "height": 480},
                "groups_watched": [],
            },
            {
                "public_id": sys_roi,
                "name": "__sys__",
                "rule_type": "behavior_only",
                "system_rule": "person_near_moto",
                "enabled": True,
                "polygon": [[0, 0], [100, 0], [100, 100], [0, 100]],
                "coordinate_space": {"mode": "pixel", "width": 640, "height": 480},
                "groups_watched": [],
            },
        ],
    }
    full_frame_always_on = [
        {
            "scope": "camera",
            "scope_public_id": cam_id,
            "config": {
                "detection": {"person_near_moto": {"enabled": True, "mode": "full_frame", "roi_ids": []}},
            },
        },
        {
            "scope": "roi",
            "scope_public_id": sys_roi,
            "config": {"behaviors": {"near_moto": {"enabled": True, "always_on": True, "confirm_seconds": 5, "schedules": []}}},
        },
    ]
    resolved_always = resolve_camera_policy(tmp_path, camera, full_frame_always_on, enable_behavior_tracking=True)
    assert sys_roi in resolved_always.near_moto_rois
    assert resolved_always.near_moto_rois[sys_roi][1].always_on is True
    assert resolved_always.near_moto_rois[sys_roi][1].confirm_seconds == 5

    scheduled_only = [
        full_frame_always_on[0],
        {
            "scope": "roi",
            "scope_public_id": sys_roi,
            "config": {
                "behaviors": {
                    "near_moto": {
                        "enabled": True,
                        "always_on": False,
                        "confirm_seconds": 5,
                        "schedules": [{"days": [1], "start": "08:00", "end": "17:00"}],
                    }
                }
            },
        },
    ]
    resolved_sched = resolve_camera_policy(tmp_path, camera, scheduled_only, enable_behavior_tracking=True)
    assert resolved_always.policy_checksum != resolved_sched.policy_checksum
