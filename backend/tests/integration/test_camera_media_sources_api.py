from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend.models import Camera
from tests.integration.test_dashboard_api import create_operator, login
from tests.integration.test_event_groups import setup
from tests.integration.test_storage_and_roi_api import _bind_app_env


@pytest.mark.integration
def test_camera_media_sources_rbac_list_and_existence_validation(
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

    # Populate valid source folders plus internal evidence/live directories that must stay hidden
    valid = media_root / "bussiness-test" / "xam-nhap" / "1796874882080_demo.mp4"
    valid.parent.mkdir(parents=True)
    valid.write_bytes(b"mp4-content")
    sample = media_root / "samples" / "gate.mp4"
    sample.parent.mkdir(parents=True)
    sample.write_bytes(b"sample-content")
    (media_root / "bussiness-test" / "xam-nhap" / "temp.part.mp4").write_bytes(b"partial")
    (media_root / "events" / str(uuid4())).mkdir(parents=True)
    (media_root / "events").joinpath(next((media_root / "events").iterdir()).name, "clip.mp4").write_bytes(b"ev")
    (media_root / "live" / "cam01").mkdir(parents=True)
    (media_root / "live" / "cam01" / "latest.jpg").write_bytes(b"img")

    assert client.get("/api/v1/cameras/media-sources", headers=user_headers).status_code == 403

    # In production mode with missing/writable local check, list & strict check still operate via RPC client
    res = client.get("/api/v1/cameras/media-sources", headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert [item["relative_path"] for item in body["items"]] == [
        "bussiness-test/xam-nhap/1796874882080_demo.mp4",
        "samples/gate.mp4",
    ]

    # Enable strict existence verification via app_env="production" (simulating live stack)
    client.app.state.settings = client.app.state.settings.model_copy(update={"app_env": "production"})

    missing_res = client.post(
        "/api/v1/cameras",
        headers=admin_headers,
        json={
            "name": "Cam Missing",
            "source_type": "file",
            "source_uri": "bussiness-test/xam-nhap/does-not-exist.mp4",
            "enabled": True,
        },
    )
    assert missing_res.status_code == 422
    assert "bussiness-test/xam-nhap/does-not-exist.mp4" in missing_res.json()["detail"]

    # Backslash relative input normalizes to POSIX before checking & saving
    ok_res = client.post(
        "/api/v1/cameras",
        headers=admin_headers,
        json={
            "name": "Cam New Clip",
            "source_type": "file",
            "source_uri": r"bussiness-test\xam-nhap\1796874882080_demo.mp4",
            "enabled": True,
        },
    )
    assert ok_res.status_code == 201
    cam_id = ok_res.json()["public_id"]

    with session_factory() as db:
        row = db.query(Camera).filter(Camera.name == "Cam New Clip").one()
        assert row.source_uri == "bussiness-test/xam-nhap/1796874882080_demo.mp4"

    # PATCH changing source_uri validates existence; PATCH toggling enabled skips source file check
    bad_patch = client.patch(
        f"/api/v1/cameras/{cam_id}",
        headers=admin_headers,
        json={"source_uri": "bussiness-test/missing.mp4"},
    )
    assert bad_patch.status_code == 422

    ok_patch = client.patch(
        f"/api/v1/cameras/{cam_id}",
        headers=admin_headers,
        json={"source_uri": "samples/gate.mp4"},
    )
    assert ok_patch.status_code == 200

    valid.unlink()
    toggle_only = client.patch(
        f"/api/v1/cameras/{cam_id}",
        headers=admin_headers,
        json={"enabled": False},
    )
    assert toggle_only.status_code == 200 and toggle_only.json()["enabled"] is False

