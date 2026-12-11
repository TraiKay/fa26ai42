from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from sqlalchemy import select

from fa26ai42_backend.models import ConfigRevision
from tests.integration.test_configuration_api import seed_role, token_headers


def request_config(expected=0, config=None):
    return {"scope":"global", "scope_public_id":None, "config_version":"2.0.0", "expected_revision":expected,
            "config":config or {"risk":{"levels_by_event_type":{"intrusion":"LOW","restricted":"HIGH","loitering":"MEDIUM"}}}}


def test_effective_defaults_and_cas_write_preserve_other_overrides(client, session_factory):
    seed_role(session_factory,"admin","admin")
    headers=token_headers(client,"admin")
    original=client.get("/api/v1/config-revisions/effective?scope=global",headers=headers)
    assert original.status_code == 200
    assert original.json()["current_revision"] == 0
    assert original.json()["effective_config"]["risk"]["levels_by_event_type"] == dict.fromkeys(("intrusion","restricted","loitering"),"HIGH")
    body=request_config(config={"timing":{"debounce_seconds":2},"risk":{"levels_by_event_type":{"intrusion":"LOW","restricted":"HIGH","loitering":"MEDIUM"}}})
    created=client.post("/api/v1/config-revisions",headers=headers,json=body)
    assert created.status_code == 201
    current=client.get("/api/v1/config-revisions/effective?scope=global",headers=headers).json()
    assert current["current_revision"] == 1
    assert current["active_override"] == body["config"]
    assert current["effective_config"]["timing"]["debounce_seconds"] == 2
    assert len(current["checksum"]) == 64
    stale=client.post("/api/v1/config-revisions",headers=headers,json=request_config())
    assert stale.status_code == 409
    with session_factory() as session:
        assert len(session.scalars(select(ConfigRevision)).all()) == 1


def test_config_v2_requires_admin_expected_revision_and_safe_global_policy(client,session_factory):
    seed_role(session_factory,"guard","user")
    seed_role(session_factory,"admin","admin")
    guard,admin=token_headers(client,"guard"),token_headers(client,"admin")
    assert client.get("/api/v1/config-revisions/effective?scope=global",headers=guard).status_code == 403
    assert client.post("/api/v1/config-revisions",headers=guard,json=request_config()).status_code == 403
    missing=request_config();missing.pop("expected_revision")
    assert client.post("/api/v1/config-revisions",headers=admin,json=missing).status_code == 422
    for config in ({"risk":{"levels_by_event_type":{"intrusion":"INVALID"}}},{"timing":{"cooldown_seconds":-1}},{"media":{"unexpected":True}},{"risk":{"base_scores":{"intrusion":90}}}):
        assert client.post("/api/v1/config-revisions",headers=admin,json=request_config(config=config)).status_code == 422
    scoped=request_config();scoped.update(scope="camera",scope_public_id=str(uuid4()))
    assert client.post("/api/v1/config-revisions",headers=admin,json=scoped).status_code == 422


def test_config_v2_concurrent_first_write_has_one_winner(client,session_factory):
    seed_role(session_factory,"admin","admin");headers=token_headers(client,"admin")
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(lambda _:client.post("/api/v1/config-revisions",headers=headers,json=request_config()).status_code,range(2)))
    assert sorted(results) == [201,409]


def test_scoped_effective_validation_and_old_client_cannot_overwrite_v2(client,session_factory):
    seed_role(session_factory,"admin","admin");headers=token_headers(client,"admin")
    camera=client.post("/api/v1/cameras",headers=headers,json={"name":"Test","source_type":"file","source_uri":"sample.mp4"}).json()
    roi=client.post(f"/api/v1/cameras/{camera['public_id']}/rois",headers=headers,json={"name":"Vùng","rule_type":"intrusion","polygon":[[0,0],[1,0],[0,1]],"coordinate_space":{"mode":"normalized","width":1,"height":1},"groups_watched":["people"]}).json()
    global_config=request_config(config={"tracker":{"track_high_threshold":.2}})
    assert client.post("/api/v1/config-revisions",headers=headers,json=global_config).status_code==201
    body=request_config(config={"detector":{"confidence_threshold":.4}});body.update(scope="camera",scope_public_id=camera["public_id"])
    assert client.post("/api/v1/config-revisions",headers=headers,json=body).status_code==201
    body=request_config(config={"timing":{"debounce_seconds":3}});body.update(scope="roi",scope_public_id=roi["public_id"])
    assert client.post("/api/v1/config-revisions",headers=headers,json=body).status_code==201
    # A per-camera override is individually valid against defaults, but conflicts with its global ancestor.
    body=request_config(1,config={"tracker":{"track_low_threshold":.3}});body.update(scope="camera",scope_public_id=camera["public_id"])
    assert client.post("/api/v1/config-revisions",headers=headers,json=body).status_code==422
    legacy={"scope":"global","scope_public_id":None,"config_version":"1.1.0","config":{"timing":{"debounce_seconds":1}}}
    assert client.post("/api/v1/config-revisions",headers=headers,json=legacy).status_code==409


def test_roi_without_camera_revision_and_deleted_parent_are_handled(client,session_factory):
    from datetime import datetime,UTC
    from fa26ai42_backend.models import Camera,Roi,User
    seed_role(session_factory,"admin","admin");headers=token_headers(client,"admin")
    with session_factory.begin() as session:
        camera=Camera(name="Test",source_type="file",source_uri="sample.mp4");session.add(camera);session.flush()
        roi=Roi(camera_id=camera.id,name="Vùng",rule_type="intrusion",polygon=[[0,0],[1,0],[0,1]],coordinate_space={"mode":"normalized","width":1,"height":1},groups_watched=["people"],groups_forbidden=[],rule_parameters={})
        session.add(roi);session.flush();roi_id=str(roi.public_id);camera_id=camera.id
    body=request_config(config={"timing":{"debounce_seconds":3}});body.update(scope="roi",scope_public_id=roi_id)
    assert client.post("/api/v1/config-revisions",headers=headers,json=body).status_code==201
    with session_factory.begin() as session:session.get(Camera,camera_id).deleted_at=datetime.now(UTC)
    assert client.post("/api/v1/config-revisions",headers=headers,json=request_config()).status_code==201


def test_effective_reports_legacy_risk_requiring_reviewed_conversion(client,session_factory):
    from fa26ai42_backend.models import User
    from fa26ai42_backend.configuration import config_checksum
    seed_role(session_factory,"admin","admin");headers=token_headers(client,"admin")
    with session_factory.begin() as session:
        actor=session.scalar(select(User).where(User.username=="admin"));config={"risk":{"base_scores":{"intrusion":70}}}
        session.add(ConfigRevision(scope="global",scope_public_id=None,revision=1,config_version="1.1.0",config=config,checksum=config_checksum(config),is_active=True,created_by_user_id=actor.id))
    assert client.get("/api/v1/config-revisions/effective?scope=global",headers=headers).status_code==409


def test_nonfinite_http_input_and_unsafe_legacy_writes_are_rejected(client,session_factory):
    import json
    seed_role(session_factory,"admin","admin");headers=token_headers(client,"admin")
    for config in ({"risk":{"base_scores":{"intrusion":90}}},{"video":{"fps":12}}):
        body={"scope":"global","scope_public_id":None,"config_version":"1.1.0","config":config}
        assert client.post("/api/v1/config-revisions",headers=headers,json=body).status_code==422
    with session_factory() as session:assert not session.scalars(select(ConfigRevision)).all()


def test_nonfinite_http_input_returns_422_without_serializing_invalid_input(client,session_factory):
    import json
    seed_role(session_factory,"admin","admin");headers=token_headers(client,"admin")
    body=request_config(config={"timing":{"debounce_seconds":float("nan")}})
    response=client.post("/api/v1/config-revisions",headers={**headers,"Content-Type":"application/json"},content=json.dumps(body))
    assert response.status_code==422
    assert "NaN" not in response.text
