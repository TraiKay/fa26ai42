from uuid import uuid4

from fa26ai42_backend.models import Camera, ConfigRevision, Roi, User
from fa26ai42_backend.runtime_export import build_runtime_snapshot, publish_runtime_snapshot


def test_runtime_snapshot_contains_enabled_sources_rois_and_scoped_overrides(session_factory):
    camera_id, roi_id, user_id = uuid4(), uuid4(), uuid4()
    with session_factory.begin() as session:
        user = User(public_id=user_id, username="exporter-test", role="admin", password_hash="unused", is_active=True)
        camera = Camera(public_id=camera_id, name="Cổng", source_type="file", source_uri="samples/test.mp4")
        disabled = Camera(name="Tắt", source_type="file", source_uri="samples/disabled.mp4", enabled=False)
        session.add_all([user, camera, disabled])
        session.flush()
        roi = Roi(public_id=roi_id, camera_id=camera.id, name="Vùng", rule_type="restricted",
                  polygon=[[0, 0], [1, 0], [0, 1]], coordinate_space={"width": 1, "height": 1, "mode": "normalized"},
                  groups_watched=[], groups_forbidden=["four_wheelers"], rule_parameters={})
        session.add(roi)
        for scope, target, config in (
            ("global", None, {"timing": {"debounce_seconds": 0.5}}),
            ("camera", camera_id, {"detector": {"confidence_threshold": 0.4}}),
            ("roi", roi_id, {"rules": {"loitering": {"duration_seconds": 35}}}),
        ):
            session.add(ConfigRevision(scope=scope, scope_public_id=target, revision=1,
                                       config_version="1.1.0", config=config, checksum="test",
                                       is_active=True, created_by_user_id=user.id))
    with session_factory() as session:
        snapshot = build_runtime_snapshot(session)
    assert len(snapshot["cameras"]) == 1
    exported = snapshot["cameras"][0]
    assert exported["public_id"] == str(camera_id) and exported["source_uri"] == "samples/test.mp4"
    assert exported["rois"][0]["coordinate_space"]["mode"] == "normalized"
    assert exported["rois"][0]["public_id"] == str(roi_id)
    assert len(snapshot["overrides"]) == 3


def test_export_uses_expiring_json_in_redis(session_factory, test_redis_url):
    import json
    from redis import Redis

    key = f"runtime-test:{uuid4()}"
    with Redis.from_url(test_redis_url) as redis, session_factory() as session:
        publish_runtime_snapshot(session, redis, key, ttl_seconds=15)
        assert json.loads(redis.get(key))["cameras"] == []
        assert 0 < redis.ttl(key) <= 15


def test_export_preserves_v2_version_and_global_manual_policy(session_factory):
    from fa26ai42_backend.configuration import config_checksum
    config={"risk":{"levels_by_event_type":{"intrusion":"LOW","restricted":"HIGH","loitering":"MEDIUM"}}}
    with session_factory.begin() as session:
        user=User(username="v2-export",password_hash="unused",role="admin",is_active=True);session.add(user);session.flush()
        session.add(ConfigRevision(scope="global",scope_public_id=None,revision=1,config_version="2.0.0",config=config,checksum=config_checksum(config),is_active=True,created_by_user_id=user.id))
    with session_factory() as session:snapshot=build_runtime_snapshot(session)
    assert snapshot["overrides"][0]["config_version"]=="2.0.0"
    assert snapshot["overrides"][0]["config"]==config
