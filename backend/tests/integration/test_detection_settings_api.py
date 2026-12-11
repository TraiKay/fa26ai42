from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import subprocess
from uuid import UUID

from fastapi.testclient import TestClient
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.models import Camera, Roi, User
from fa26ai42_backend.runtime_export import build_runtime_snapshot
from fa26ai42_backend.security import hash_password

REPO_ROOT = Path(__file__).resolve().parents[3]
SQUARE_POLY = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
NORM_SPACE = {"width": 1, "height": 1, "mode": "normalized"}


def _seed_roles(
    client: TestClient,
    factory: sessionmaker[Session],
) -> tuple[dict[str, str], dict[str, str]]:
    with factory.begin() as session:
        session.add(
            User(
                username="admin",
                password_hash=hash_password("password-123"),
                role="admin",
                is_active=True,
            )
        )
        session.add(
            User(
                username="operator",
                password_hash=hash_password("password-123"),
                role="user",
                is_active=True,
            )
        )
    admin_tok = client.post(
        "/api/v1/auth/token",
        json={"username": "admin", "password": "password-123"},
    ).json()["access_token"]
    user_tok = client.post(
        "/api/v1/auth/token",
        json={"username": "operator", "password": "password-123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {admin_tok}"}, {"Authorization": f"Bearer {user_tok}"}


def _create_camera(client: TestClient, headers: dict[str, str], name: str = "Cổng chính") -> str:
    res = client.post(
        "/api/v1/cameras",
        json={
            "name": name,
            "source_type": "rtsp",
            "source_uri": "rtsp://camera.internal:554/stream1",
            "secret_ref": "CAMERA_SECRET_REF",
            "enabled": True,
        },
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()["public_id"]


def _create_roi(
    client: TestClient,
    headers: dict[str, str],
    camera_id: str,
    *,
    name: str,
    rule_type: str,
    groups_watched: list[str] | None = None,
    groups_forbidden: list[str] | None = None,
    rule_parameters: dict[str, object] | None = None,
    enabled: bool = True,
) -> str:
    res = client.post(
        f"/api/v1/cameras/{camera_id}/rois",
        json={
            "name": name,
            "rule_type": rule_type,
            "polygon": SQUARE_POLY,
            "coordinate_space": NORM_SPACE,
            "groups_watched": groups_watched if groups_watched is not None else ["people"],
            "groups_forbidden": groups_forbidden if groups_forbidden is not None else [],
            "rule_parameters": rule_parameters if rule_parameters is not None else {},
            "enabled": enabled,
        },
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()["public_id"]


def test_detection_settings_permissions_safe_read_and_cas_conflicts(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    admin_headers, user_headers = _seed_roles(client, session_factory)
    cam_id = _create_camera(client, admin_headers, "Cổng trước")
    roi_id = _create_roi(
        client,
        admin_headers,
        cam_id,
        name="Sân trước",
        rule_type="intrusion",
    )

    user_get = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=user_headers)
    assert user_get.status_code == 200
    payload = user_get.json()
    assert payload["camera_id"] == cam_id
    assert payload["camera_name"] == "Cổng trước"
    assert payload["current_revision"] == 0
    assert payload["config_version"] == "3.0.0"
    assert "source_uri" not in json.dumps(payload)
    assert "CAMERA_SECRET_REF" not in json.dumps(payload)
    assert payload["rules"]["intrusion"]["selected_roi_ids"] == [roi_id]
    assert payload["rules"]["restricted"]["status"] == "unconfigured"
    assert payload["worker_status"]["status"] == "unknown"

    forbidden = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": 0,
            "expected_context_checksum": payload["context_checksum"],
            "rules": {"long_presence": {"enabled": False}},
        },
        headers=user_headers,
    )
    assert forbidden.status_code == 403

    stale_rev = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": 99,
            "expected_context_checksum": payload["context_checksum"],
            "rules": {"long_presence": {"enabled": False}},
        },
        headers=admin_headers,
    )
    assert stale_rev.status_code == 409

    # Mutate an ROI directly so context_checksum changes while camera revision stays 0
    patch_roi = client.patch(
        f"/api/v1/rois/{roi_id}",
        json={"enabled": False},
        headers=admin_headers,
    )
    assert patch_roi.status_code == 200

    stale_ctx = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": 0,
            "expected_context_checksum": payload["context_checksum"],
            "rules": {"long_presence": {"enabled": False}},
        },
        headers=admin_headers,
    )
    assert stale_ctx.status_code == 409


def test_detection_settings_validation_and_disabled_restricted_full_frame(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    admin_headers, _ = _seed_roles(client, session_factory)
    cam_a = _create_camera(client, admin_headers, "Camera A")
    cam_b = _create_camera(client, admin_headers, "Camera B")
    other_roi = _create_roi(client, admin_headers, cam_b, name="ROI B", rule_type="intrusion")
    loiter_roi = _create_roi(
        client,
        admin_headers,
        cam_a,
        name="Hành lang A",
        rule_type="loitering",
        rule_parameters={"dwell_seconds": 30},
    )

    state = client.get(f"/api/v1/cameras/{cam_a}/detection-settings", headers=admin_headers).json()
    ctx = state["context_checksum"]

    # Restricted full_frame enabled without groups_forbidden -> 422
    res_no_forbidden = client.patch(
        f"/api/v1/cameras/{cam_a}/detection-settings",
        json={
            "expected_revision": 0,
            "expected_context_checksum": ctx,
            "rules": {"restricted": {"enabled": True, "mode": "full_frame", "roi_ids": []}},
        },
        headers=admin_headers,
    )
    assert res_no_forbidden.status_code == 422

    # person_near_moto full_frame enabled without schedule -> 422
    res_no_sched = client.patch(
        f"/api/v1/cameras/{cam_a}/detection-settings",
        json={
            "expected_revision": 0,
            "expected_context_checksum": ctx,
            "rules": {"person_near_moto": {"enabled": True, "mode": "full_frame", "roi_ids": []}},
        },
        headers=admin_headers,
    )
    assert res_no_sched.status_code == 422

    # Wrong camera ROI -> 422
    res_other_cam = client.patch(
        f"/api/v1/cameras/{cam_a}/detection-settings",
        json={
            "expected_revision": 0,
            "expected_context_checksum": ctx,
            "rules": {"intrusion": {"enabled": True, "mode": "selected_rois", "roi_ids": [other_roi]}},
        },
        headers=admin_headers,
    )
    assert res_other_cam.status_code == 422

    # Wrong rule ROI -> 422
    res_wrong_rule = client.patch(
        f"/api/v1/cameras/{cam_a}/detection-settings",
        json={
            "expected_revision": 0,
            "expected_context_checksum": ctx,
            "rules": {"intrusion": {"enabled": True, "mode": "selected_rois", "roi_ids": [loiter_roi]}},
        },
        headers=admin_headers,
    )
    assert res_wrong_rule.status_code == 422

    # Full-frame with non-empty roi_ids -> 422
    res_mixed = client.patch(
        f"/api/v1/cameras/{cam_a}/detection-settings",
        json={
            "expected_revision": 0,
            "expected_context_checksum": ctx,
            "rules": {"loitering": {"enabled": True, "mode": "full_frame", "roi_ids": [loiter_roi]}},
        },
        headers=admin_headers,
    )
    assert res_mixed.status_code == 422

    # Disabled restricted full-frame without groups_forbidden succeeds and creates NO invalid system ROI
    saved = client.patch(
        f"/api/v1/cameras/{cam_a}/detection-settings",
        json={
            "expected_revision": 0,
            "expected_context_checksum": ctx,
            "rules": {"restricted": {"enabled": False, "mode": "full_frame", "roi_ids": []}},
        },
        headers=admin_headers,
    )
    assert saved.status_code == 200, saved.text
    saved_payload = saved.json()
    assert saved_payload["config_version"] == "3.1.0"
    assert saved_payload["rules"]["restricted"]["enabled"] is False
    assert saved_payload["rules"]["restricted"]["mode"] == "full_frame"
    assert saved_payload["rules"]["restricted"]["full_frame_roi_id"] is None

    with session_factory() as session:
        cam_row = session.scalar(select(Camera).where(Camera.public_id == UUID(cam_a)))
        assert cam_row is not None
        sys_rows = session.scalars(
            select(Roi).where(Roi.camera_id == cam_row.id, Roi.system_rule == "restricted")
        ).all()
        assert sys_rows == []


def test_system_rois_protection_3_1_preservation_and_worker_status(
    client: TestClient,
    session_factory: sessionmaker[Session],
    test_redis_url: str,
) -> None:
    admin_headers, _ = _seed_roles(client, session_factory)
    cam_id = _create_camera(client, admin_headers, "Cổng kiểm soát")
    user_roi_id = _create_roi(client, admin_headers, cam_id, name="Lối xe", rule_type="intrusion")

    # Reserved prefix rejected via /rois POST
    bad_prefix = client.post(
        f"/api/v1/cameras/{cam_id}/rois",
        json={
            "name": "__system__:intrusion",
            "rule_type": "intrusion",
            "polygon": SQUARE_POLY,
            "coordinate_space": NORM_SPACE,
            "groups_watched": ["people"],
            "groups_forbidden": [],
            "rule_parameters": {},
            "enabled": True,
        },
        headers=admin_headers,
    )
    assert bad_prefix.status_code == 422

    initial = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()
    r1 = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": initial["current_revision"],
            "expected_context_checksum": initial["context_checksum"],
            "rules": {
                "intrusion": {
                    "enabled": True,
                    "mode": "full_frame",
                    "roi_ids": [],
                    "full_frame_parameters": {"groups_watched": ["people", "two_wheelers"]},
                },
                "restricted": {
                    "enabled": True,
                    "mode": "full_frame",
                    "roi_ids": [],
                    "full_frame_parameters": {"groups_forbidden": ["four_wheelers"]},
                },
                "loitering": {
                    "enabled": True,
                    "mode": "full_frame",
                    "roi_ids": [],
                    "full_frame_parameters": {"groups_watched": ["people"], "dwell_seconds": 45},
                },
                "person_near_moto": {
                    "enabled": True,
                    "mode": "full_frame",
                    "roi_ids": [],
                    "full_frame_parameters": {
                        "near_moto": {
                            "enabled": True,
                            "schedules": [{"days": [1, 2, 3, 4, 5], "start": "08:00", "end": "17:00"}],
                            "distance_ratio": 0.4,
                        }
                    },
                },
                "long_presence": {"enabled": False},
                "gathering": {"enabled": True},
            },
        },
        headers=admin_headers,
    )
    assert r1.status_code == 200, r1.text
    p1 = r1.json()
    assert p1["config_version"] == "3.1.0"
    sys_near_id = p1["rules"]["person_near_moto"]["full_frame_roi_id"]
    sys_int_id = p1["rules"]["intrusion"]["full_frame_roi_id"]
    assert sys_near_id is not None and sys_int_id is not None

    # Repeat save updates existing system ROIs without creating duplicates
    r2 = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": p1["current_revision"],
            "expected_context_checksum": p1["context_checksum"],
            "rules": {
                "person_near_moto": {
                    "enabled": True,
                    "mode": "full_frame",
                    "roi_ids": [],
                    "full_frame_parameters": {
                        "near_moto": {
                            "enabled": True,
                            "schedules": [{"days": [1, 3, 5], "start": "09:00", "end": "18:00"}],
                        }
                    },
                }
            },
        },
        headers=admin_headers,
    )
    assert r2.status_code == 200, r2.text
    p2 = r2.json()
    assert p2["rules"]["person_near_moto"]["full_frame_roi_id"] == sys_near_id

    # GET /rois hides __system__:* ROIs; PATCH/DELETE on system ROI returns 409
    visible_rois = client.get(f"/api/v1/cameras/{cam_id}/rois", headers=admin_headers)
    assert visible_rois.status_code == 200
    assert [item["public_id"] for item in visible_rois.json()] == [user_roi_id]
    assert client.patch(f"/api/v1/rois/{sys_near_id}", json={"enabled": False}, headers=admin_headers).status_code == 409
    assert client.delete(f"/api/v1/rois/{sys_near_id}", headers=admin_headers).status_code == 409

    with session_factory() as session:
        cam_row = session.scalar(select(Camera).where(Camera.public_id == UUID(cam_id)))
        assert cam_row is not None
        sys_rows = session.scalars(select(Roi).where(Roi.camera_id == cam_row.id, Roi.system_rule.is_not(None))).all()
        assert len(sys_rows) == 4
        near_row = next(row for row in sys_rows if row.system_rule == "person_near_moto")
        assert near_row.rule_type == "behavior_only"

        # Verify desired_policy_checksum parity with AI resolve_camera_policy() in ai-worker venv
        snapshot = build_runtime_snapshot(session)
        ai_python = REPO_ROOT / "ai-worker" / ".venv" / "Scripts" / "python.exe"
        if not ai_python.exists():
            ai_python = REPO_ROOT / "ai-worker" / ".venv" / "bin" / "python"
        proc = subprocess.run(
            [
                str(ai_python),
                "-c",
                (
                    "import json, sys; from pathlib import Path; "
                    "from app.policy_runtime import resolve_camera_policy; "
                    "snap = json.load(sys.stdin); "
                    "res = resolve_camera_policy(Path(sys.argv[1]), snap['cameras'][0], "
                    "snap['overrides'], enable_behavior_tracking=True); "
                    "print(res.policy_checksum)"
                ),
                str(REPO_ROOT),
            ],
            input=json.dumps(snapshot),
            text=True,
            capture_output=True,
            cwd=str(REPO_ROOT / "ai-worker"),
            env={**os.environ, "YOLO_CONFIG_DIR": str(REPO_ROOT / "ai-worker" / ".runtime")},
            check=False,
        )
        assert proc.returncode == 0, f"ai-worker subprocess failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
        assert p2["worker_status"]["desired_policy_checksum"] == proc.stdout.strip()

    # ConfigRevision API rejects 3.0.0 downgrade with 409 and preserves detection on 3.1.0 save
    downgrade = client.post(
        "/api/v1/config-revisions",
        json={
            "scope": "camera",
            "scope_public_id": cam_id,
            "config_version": "3.0.0",
            "expected_revision": p2["current_revision"],
            "config": {"detector": {"confidence_threshold": 0.45}},
        },
        headers=admin_headers,
    )
    assert downgrade.status_code == 409

    upgrade_detector = client.post(
        "/api/v1/config-revisions",
        json={
            "scope": "camera",
            "scope_public_id": cam_id,
            "config_version": "3.1.0",
            "expected_revision": p2["current_revision"],
            "config": {"detector": {"confidence_threshold": 0.45}},
        },
        headers=admin_headers,
    )
    assert upgrade_detector.status_code == 201, upgrade_detector.text
    assert "detection" in upgrade_detector.json()["config"]
    assert "behaviors" in upgrade_detector.json()["config"]

    beh_rev = client.post(
        "/api/v1/config-revisions",
        json={
            "scope": "camera",
            "scope_public_id": cam_id,
            "config_version": "3.1.0",
            "expected_revision": upgrade_detector.json()["revision"],
            "config": {"behaviors": {"presence": {"threshold_seconds": 15}}},
        },
        headers=admin_headers,
    )
    assert beh_rev.status_code == 201, beh_rev.text
    assert "detection" in beh_rev.json()["config"]
    assert beh_rev.json()["config"]["behaviors"]["presence"]["threshold_seconds"] == 15

    # Worker status transitions with real Redis and simulated failure/down
    real_redis = Redis.from_url(test_redis_url, decode_responses=True)
    key = f"camera-rule-status-v1:{cam_id}"
    real_redis.delete(key)
    client.app.state.live_redis = real_redis
    try:
        desired = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()[
            "worker_status"
        ]["desired_policy_checksum"]
        now_iso = datetime.now(UTC).isoformat()

        real_redis.set(
            key,
            json.dumps(
                {
                    "camera_id": cam_id,
                    "camera_session_id": "sess-1",
                    "applied_policy_checksum": desired,
                    "status": "applied",
                    "heartbeat_at": now_iso,
                    "frame_sequence": 12,
                }
            ),
        )
        applied_res = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()
        assert applied_res["worker_status"]["status"] == "applied"
        assert applied_res["worker_status"]["frame_sequence"] == 12

        real_redis.set(
            key,
            json.dumps(
                {
                    "camera_id": cam_id,
                    "camera_session_id": "sess-1",
                    "applied_policy_checksum": "0" * 64,
                    "status": "applied",
                    "heartbeat_at": now_iso,
                    "frame_sequence": 13,
                }
            ),
        )
        pending_res = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()
        assert pending_res["worker_status"]["status"] == "pending"

        real_redis.set(
            key,
            json.dumps(
                {
                    "camera_id": cam_id,
                    "camera_session_id": "sess-1",
                    "applied_policy_checksum": desired,
                    "status": "failed",
                    "heartbeat_at": now_iso,
                    "error_code": "invalid_policy",
                }
            ),
        )
        failed_res = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()
        assert failed_res["worker_status"]["status"] == "failed"
        assert failed_res["worker_status"]["error_code"] == "invalid_policy"

        old_iso = (datetime.now(UTC) - timedelta(seconds=120)).isoformat()
        real_redis.set(
            key,
            json.dumps(
                {
                    "camera_id": cam_id,
                    "camera_session_id": "sess-1",
                    "applied_policy_checksum": desired,
                    "status": "applied",
                    "heartbeat_at": old_iso,
                }
            ),
        )
        stale_res = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()
        assert stale_res["worker_status"]["status"] == "stale"

        class BrokenRedis:
            def get(self, _k: str) -> None:
                raise RedisError("redis unreachable")

        client.app.state.live_redis = BrokenRedis()
        broken_res = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()
        assert broken_res["worker_status"]["status"] == "unknown"
    finally:
        real_redis.delete(key)
        real_redis.close()
        client.app.state.live_redis = None


def _ai_desired_checksum(session: Session) -> str:
    snapshot = build_runtime_snapshot(session)
    ai_python = REPO_ROOT / "ai-worker" / ".venv" / "Scripts" / "python.exe"
    if not ai_python.exists():
        ai_python = REPO_ROOT / "ai-worker" / ".venv" / "bin" / "python"
    proc = subprocess.run(
        [
            str(ai_python),
            "-c",
            (
                "import json, sys; from pathlib import Path; "
                "from app.policy_runtime import resolve_camera_policy; "
                "snap = json.load(sys.stdin); "
                "res = resolve_camera_policy(Path(sys.argv[1]), snap['cameras'][0], "
                "snap['overrides'], enable_behavior_tracking=True); "
                "print(res.policy_checksum)"
            ),
            str(REPO_ROOT),
        ],
        input=json.dumps(snapshot),
        text=True,
        capture_output=True,
        cwd=str(REPO_ROOT / "ai-worker"),
        env={**os.environ, "YOLO_CONFIG_DIR": str(REPO_ROOT / "ai-worker" / ".runtime")},
        check=False,
    )
    assert proc.returncode == 0, f"ai-worker subprocess failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    return proc.stdout.strip()


def test_detection_settings_threshold_seconds_edit_and_ai_checksum_parity(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    admin_headers, user_headers = _seed_roles(client, session_factory)
    cam_id = _create_camera(client, admin_headers, "Cổng ngưỡng")

    initial = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers)
    assert initial.status_code == 200
    init_body = initial.json()
    assert init_body["rules"]["long_presence"]["threshold_seconds"] == 60.0
    assert init_body["rules"]["long_presence"]["reason_code"] is None
    assert init_body["rules"]["gathering"]["threshold_seconds"] == 30.0
    assert init_body["rules"]["gathering"]["reason_code"] is None

    # User cannot PATCH threshold_seconds
    user_patch = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": init_body["current_revision"],
            "expected_context_checksum": init_body["context_checksum"],
            "rules": {"long_presence": {"threshold_seconds": 45}},
        },
        headers=user_headers,
    )
    assert user_patch.status_code == 403

    # Validation rejects <= 0, > 86400, boolean, extra fields
    for bad_rule in (
        {"threshold_seconds": 0},
        {"threshold_seconds": -5.5},
        {"threshold_seconds": 86400.1},
        {"threshold_seconds": True},
        {"threshold_seconds": 15, "unknown_flag": 1},
    ):
        bad_res = client.patch(
            f"/api/v1/cameras/{cam_id}/detection-settings",
            json={
                "expected_revision": init_body["current_revision"],
                "expected_context_checksum": init_body["context_checksum"],
                "rules": {"long_presence": bad_rule},
            },
            headers=admin_headers,
        )
        assert bad_res.status_code == 422, f"Expected 422 for {bad_rule}, got {bad_res.status_code}"

    # Threshold-only PATCH preserves enabled=True on both rules & updates 3.1.0 ConfigRevision
    p1 = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": init_body["current_revision"],
            "expected_context_checksum": init_body["context_checksum"],
            "rules": {
                "long_presence": {"threshold_seconds": 45.5},
                "gathering": {"threshold_seconds": 90},
            },
        },
        headers=admin_headers,
    )
    assert p1.status_code == 200, p1.text
    b1 = p1.json()
    assert b1["config_version"] == "3.1.0"
    assert b1["current_revision"] == 1
    assert b1["rules"]["long_presence"]["enabled"] is True
    assert b1["rules"]["long_presence"]["threshold_seconds"] == 45.5
    assert b1["rules"]["gathering"]["enabled"] is False
    assert b1["rules"]["gathering"]["threshold_seconds"] == 90.0
    assert b1["worker_status"]["desired_policy_checksum"] != init_body["worker_status"]["desired_policy_checksum"]

    beh_eff = client.get(
        f"/api/v1/config-revisions/behaviors?scope=camera&scope_public_id={cam_id}",
        headers=admin_headers,
    )
    assert beh_eff.status_code == 200, beh_eff.text
    assert beh_eff.json()["effective_config"]["presence"]["threshold_seconds"] == 45.5
    assert beh_eff.json()["effective_config"]["gathering"]["threshold_seconds"] == 90.0

    with session_factory() as session:
        assert b1["worker_status"]["desired_policy_checksum"] == _ai_desired_checksum(session)

    # Combined enabled + threshold PATCH (and omitted enabled preserved via null)
    p2 = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": b1["current_revision"],
            "expected_context_checksum": b1["context_checksum"],
            "rules": {
                "long_presence": {"enabled": False, "threshold_seconds": 120.25},
                "gathering": {"enabled": True, "threshold_seconds": 12.5},
            },
        },
        headers=admin_headers,
    )
    assert p2.status_code == 200, p2.text
    b2 = p2.json()
    assert b2["rules"]["long_presence"]["enabled"] is False
    assert b2["rules"]["long_presence"]["status"] == "disabled"
    assert b2["rules"]["long_presence"]["threshold_seconds"] == 120.25
    assert b2["rules"]["long_presence"]["reason_code"] is None
    assert b2["rules"]["gathering"]["enabled"] is True
    assert b2["rules"]["gathering"]["threshold_seconds"] == 12.5
    p3 = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": b2["current_revision"],
            "expected_context_checksum": b2["context_checksum"],
            "rules": {"gathering": {"enabled": None, "threshold_seconds": 18.5}},
        },
        headers=admin_headers,
    )
    assert p3.status_code == 200, p3.text
    b3 = p3.json()
    assert b3["rules"]["gathering"]["enabled"] is True
    assert b3["rules"]["gathering"]["threshold_seconds"] == 18.5
    with session_factory() as session:
        assert b3["worker_status"]["desired_policy_checksum"] == _ai_desired_checksum(session)


def test_detection_settings_structured_reason_codes(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    admin_headers, _ = _seed_roles(client, session_factory)
    cam_id = _create_camera(client, admin_headers, "Cam Reason")
    intr_roi = _create_roi(client, admin_headers, cam_id, name="Sân trước", rule_type="intrusion")
    rest_roi = _create_roi(
        client,
        admin_headers,
        cam_id,
        name="Vùng cấm",
        rule_type="restricted",
        groups_watched=[],
        groups_forbidden=["people"],
    )
    nm_roi = _create_roi(client, admin_headers, cam_id, name="Bãi xe", rule_type="intrusion")

    # Initial unconfigured near_moto (no schedules) -> roi_none_selected for person_near_moto, active for intrusion & restricted
    s0 = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()
    assert s0["rules"]["intrusion"]["reason_code"] is None
    assert s0["rules"]["person_near_moto"]["reason_code"] == "roi_none_selected"

    # Select intr_roi while enabled, then disable intr_roi -> disabled status vs roi_none_selected on loitering
    s_bad_rois = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": s0["current_revision"],
            "expected_context_checksum": s0["context_checksum"],
            "rules": {
                "intrusion": {"enabled": False, "mode": "selected_rois", "roi_ids": [intr_roi]},
                "person_near_moto": {"enabled": False, "mode": "full_frame", "roi_ids": []},
            },
        },
        headers=admin_headers,
    )
    assert s_bad_rois.status_code == 200, s_bad_rois.text
    assert client.patch(f"/api/v1/rois/{intr_roi}", json={"enabled": False}, headers=admin_headers).status_code == 200
    s1 = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()
    assert s1["rules"]["intrusion"]["reason_code"] is None
    assert s1["rules"]["restricted"]["reason_code"] is None
    assert s1["rules"]["loitering"]["reason_code"] == "roi_none_selected"

    # Also verify restricted_roi_missing_groups response mapping for legacy/in-memory empty forbidden ROI
    from types import SimpleNamespace
    from fa26ai42_backend.detection_settings import _build_detection_response
    legacy_rest = SimpleNamespace(
        public_id=UUID(rest_roi),
        name="Vùng cấm rỗng",
        rule_type="restricted",
        system_rule=None,
        enabled=True,
        polygon=SQUARE_POLY,
        coordinate_space=NORM_SPACE,
        groups_watched=[],
        groups_forbidden=[],
        rule_parameters={},
        revision=1,
    )
    legacy_view = _build_detection_response(
        camera=SimpleNamespace(public_id=UUID(cam_id), name="Legacy Cam"),
        state={
            "global_rev": None,
            "camera_rev": None,
            "rois": [legacy_rest],
            "roi_revs": {},
            "context_checksum": "0" * 64,
        },
        redis=None,
    )
    assert legacy_view["rules"]["restricted"]["reason_code"] == "restricted_roi_missing_groups"

    # Force invalid enabled configurations in active camera revision/ROI to check remaining unconfigured & outside_schedule codes
    from fa26ai42_backend.models import ConfigRevision
    with session_factory.begin() as session:
        cam_rev = session.scalar(
            select(ConfigRevision).where(
                ConfigRevision.scope == "camera",
                ConfigRevision.scope_public_id == UUID(cam_id),
                ConfigRevision.is_active.is_(True),
            )
        )
        assert cam_rev is not None
        cfg = dict(cam_rev.config)
        det = dict(cfg["detection"])
        det["intrusion"] = {"enabled": True, "mode": "selected_rois", "roi_ids": [intr_roi]}
        det["person_near_moto"] = {"enabled": True, "mode": "selected_rois", "roi_ids": [nm_roi]}
        det["restricted"] = {"enabled": True, "mode": "full_frame", "roi_ids": []}
        cfg["detection"] = det
        cam_rev.config = cfg

    s2 = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()
    assert s2["rules"]["intrusion"]["reason_code"] == "roi_missing_or_disabled"
    assert s2["rules"]["person_near_moto"]["reason_code"] == "near_moto_roi_unconfigured"
    assert s2["rules"]["restricted"]["reason_code"] == "restricted_full_frame_missing_groups"

    # Also exercise near_moto_full_frame_unconfigured & outside_schedule
    from datetime import timezone
    vn_now = datetime.now(timezone(timedelta(hours=7)))
    other_day = (vn_now.isoweekday() % 7) + 1
    with session_factory.begin() as session:
        cam_rev = session.scalar(
            select(ConfigRevision).where(
                ConfigRevision.scope == "camera",
                ConfigRevision.scope_public_id == UUID(cam_id),
                ConfigRevision.is_active.is_(True),
            )
        )
        assert cam_rev is not None
        cfg = dict(cam_rev.config)
        cfg["detection"] = {**cfg["detection"], "person_near_moto": {"enabled": True, "mode": "full_frame", "roi_ids": []}}
        cam_rev.config = cfg

    s3 = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()
    assert s3["rules"]["person_near_moto"]["reason_code"] == "near_moto_full_frame_unconfigured"

    # Give nm_roi an outside-schedule window for tomorrow's weekday and verify outside_schedule
    nm_rev = client.post(
        "/api/v1/config-revisions",
        json={
            "scope": "roi",
            "scope_public_id": nm_roi,
            "config_version": "3.1.0",
            "expected_revision": 0,
            "config": {
                "behaviors": {
                    "near_moto": {
                        "enabled": True,
                        "schedules": [{"days": [other_day], "start": "01:00", "end": "02:00"}],
                    }
                }
            },
        },
        headers=admin_headers,
    )
    assert nm_rev.status_code == 201, nm_rev.text
    s4_ctx = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers).json()
    p_nm = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": s4_ctx["current_revision"],
            "expected_context_checksum": s4_ctx["context_checksum"],
            "rules": {
                "intrusion": {"enabled": False, "mode": "full_frame", "roi_ids": []},
                "restricted": {"enabled": False, "mode": "full_frame", "roi_ids": []},
                "person_near_moto": {"enabled": True, "mode": "selected_rois", "roi_ids": [nm_roi]},
            },
        },
        headers=admin_headers,
    )
    assert p_nm.status_code == 200, p_nm.text
    assert p_nm.json()["rules"]["person_near_moto"]["status"] == "outside_schedule"
    assert p_nm.json()["rules"]["person_near_moto"]["reason_code"] == "outside_schedule"


def test_detection_settings_near_moto_5s_default_always_on_and_roi_overrides(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    admin_headers, _ = _seed_roles(client, session_factory)
    cam_id = _create_camera(client, admin_headers, "Cổng gần xe")
    other_cam = _create_camera(client, admin_headers, "Cam khác")
    nm_roi = _create_roi(client, admin_headers, cam_id, name="Bãi đỗ xe", rule_type="intrusion")
    other_roi = _create_roi(client, admin_headers, other_cam, name="Bãi khác", rule_type="intrusion")

    init = client.get(f"/api/v1/cameras/{cam_id}/detection-settings", headers=admin_headers)
    assert init.status_code == 200, init.text
    b0 = init.json()
    nm0 = b0["rules"]["person_near_moto"]
    assert nm0["full_frame_parameters"]["near_moto"]["confirm_seconds"] == 5.0
    assert nm0["full_frame_parameters"]["near_moto"]["always_on"] is False
    assert nm0["available_rois"][0]["near_moto"]["confirm_seconds"] == 5.0
    assert nm0["available_rois"][0]["near_moto"]["always_on"] is False

    # Reject boolean confirm_seconds or roi_near_moto_overrides on wrong rule or foreign ROI
    for bad_rules in (
        {"person_near_moto": {"enabled": True, "mode": "full_frame", "roi_ids": [], "full_frame_parameters": {"near_moto": {"enabled": True, "always_on": True, "confirm_seconds": True, "schedules": []}}}},
        {"intrusion": {"roi_near_moto_overrides": {nm_roi: {"enabled": True, "always_on": True}}}},
        {"person_near_moto": {"enabled": True, "mode": "selected_rois", "roi_ids": [nm_roi], "roi_near_moto_overrides": {other_roi: {"enabled": True, "always_on": True}}}},
        {"person_near_moto": {"enabled": True, "mode": "selected_rois", "roi_ids": [nm_roi], "roi_near_moto_overrides": {nm_roi: {"enabled": True, "always_on": False, "schedules": []}}}},
    ):
        bad_res = client.patch(
            f"/api/v1/cameras/{cam_id}/detection-settings",
            json={
                "expected_revision": b0["current_revision"],
                "expected_context_checksum": b0["context_checksum"],
                "rules": bad_rules,
            },
            headers=admin_headers,
        )
        assert bad_res.status_code == 422, f"Expected 422 for {bad_rules}, got {bad_res.status_code}"

    # Full-frame with always_on=True, confirm_seconds=7.5, and preserved out-of-schedule slot
    now_local = datetime.now(UTC) + timedelta(hours=7)
    other_day = 1 if now_local.isoweekday() != 1 else 2
    saved_slot = [{"days": [other_day], "start": "01:00", "end": "02:00"}]
    p1 = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": b0["current_revision"],
            "expected_context_checksum": b0["context_checksum"],
            "rules": {
                "person_near_moto": {
                    "enabled": True,
                    "mode": "full_frame",
                    "roi_ids": [],
                    "full_frame_parameters": {
                        "near_moto": {
                            "enabled": True,
                            "always_on": True,
                            "confirm_seconds": 7.5,
                            "schedules": saved_slot,
                        }
                    },
                }
            },
        },
        headers=admin_headers,
    )
    assert p1.status_code == 200, p1.text
    b1 = p1.json()
    nm1 = b1["rules"]["person_near_moto"]
    assert nm1["status"] == "active" and nm1["ready"] is True
    assert nm1["full_frame_parameters"]["near_moto"]["always_on"] is True
    assert nm1["full_frame_parameters"]["near_moto"]["confirm_seconds"] == 7.5
    assert nm1["full_frame_parameters"]["near_moto"]["schedules"] == saved_slot
    with session_factory() as session:
        assert b1["worker_status"]["desired_policy_checksum"] == _ai_desired_checksum(session)

    # Toggle always_on off without resending schedules -> preserves saved_slot & transitions to outside_schedule
    p2 = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": b1["current_revision"],
            "expected_context_checksum": b1["context_checksum"],
            "rules": {
                "person_near_moto": {
                    "enabled": True,
                    "mode": "full_frame",
                    "roi_ids": [],
                    "full_frame_parameters": {"near_moto": {"always_on": False}},
                }
            },
        },
        headers=admin_headers,
    )
    assert p2.status_code == 200, p2.text
    b2 = p2.json()
    nm2 = b2["rules"]["person_near_moto"]
    assert nm2["status"] == "outside_schedule"
    assert nm2["reason_code"] == "outside_schedule"
    assert nm2["full_frame_parameters"]["near_moto"]["always_on"] is False
    assert nm2["full_frame_parameters"]["near_moto"]["schedules"] == saved_slot

    # Selected ROIs + inline roi_near_moto_overrides in a single atomic PATCH
    p3 = client.patch(
        f"/api/v1/cameras/{cam_id}/detection-settings",
        json={
            "expected_revision": b2["current_revision"],
            "expected_context_checksum": b2["context_checksum"],
            "rules": {
                "person_near_moto": {
                    "enabled": True,
                    "mode": "selected_rois",
                    "roi_ids": [nm_roi],
                    "roi_near_moto_overrides": {
                        nm_roi: {
                            "enabled": True,
                            "always_on": True,
                            "confirm_seconds": 9.5,
                            "schedules": saved_slot,
                        }
                    },
                }
            },
        },
        headers=admin_headers,
    )
    assert p3.status_code == 200, p3.text
    b3 = p3.json()
    nm3 = b3["rules"]["person_near_moto"]
    assert nm3["mode"] == "selected_rois"
    assert nm3["selected_roi_ids"] == [nm_roi]
    assert nm3["status"] == "active" and nm3["ready"] is True
    roi_nm = nm3["available_rois"][0]["near_moto"]
    assert roi_nm["enabled"] is True
    assert roi_nm["always_on"] is True
    assert roi_nm["confirm_seconds"] == 9.5
    assert roi_nm["schedules"] == saved_slot
    with session_factory() as session:
        assert b3["worker_status"]["desired_policy_checksum"] == _ai_desired_checksum(session)
