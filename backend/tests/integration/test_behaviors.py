import asyncio
import json
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from redis.asyncio import Redis
from sqlalchemy import func, select

from fa26ai42_backend.alert_config import load_alert_policy
from fa26ai42_backend.alert_deliveries import DeliveryWorker
from fa26ai42_backend.alert_dispatch import AlertDispatcher
from fa26ai42_backend.behavior_ingestion import BehaviorIngestion, expire_stale_behaviors
from fa26ai42_backend.models import AlertChannel, AlertDelivery, BehaviorHandlingTransition, BehaviorOccurrence, Camera, User
from fa26ai42_backend.redis_behaviors import RedisBehaviorConsumer
from fa26ai42_backend.security import hash_password


async def test_history_retry_handling_configuration_and_dashboard_delivery(client, session_factory, tmp_path, test_redis_url):
    camera_id, session_id, occurrence_id, channel_id = (uuid4() for _ in range(4))
    with session_factory.begin() as session:
        session.add_all([User(username="behavior-admin", role="admin", password_hash=hash_password("behavior-password"), is_active=True),
                         User(username="behavior-guard", role="user", password_hash=hash_password("behavior-password"), is_active=True),
                         Camera(public_id=camera_id, name="Camera test", source_type="file", source_uri="samples/test.mp4", enabled=True),
                         AlertChannel(public_id=channel_id, name="Dashboard test", channel_type="dashboard", enabled=True)])

    def headers(name):
        response = client.post("/api/v1/auth/token", json={"username": name, "password": "behavior-password"})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    admin, guard = headers("behavior-admin"), headers("behavior-guard")
    config = {"scope":"global", "scope_public_id":None, "expected_revision":0, "config_version":"2.1.0",
              "config":{"behaviors":{"channels_by_kind":{"long_presence":[str(channel_id)]},"presence":{"threshold_seconds":61}}}}
    assert client.post("/api/v1/config-revisions", json=config, headers=guard).status_code == 403
    created = client.post("/api/v1/config-revisions", json=config, headers=admin)
    assert created.status_code == 201, created.text
    assert client.post("/api/v1/config-revisions", json=config, headers=admin).status_code == 409
    changed = {**config,"expected_revision":1,"config":{"behaviors":{"presence":{"enabled":False}}}}
    assert client.post("/api/v1/config-revisions", json=changed, headers=admin).status_code == 201
    effective = client.get("/api/v1/config-revisions/behaviors?scope=global", headers=admin).json()["effective_config"]
    assert effective["presence"] == {"enabled":False,"threshold_seconds":61,"classes":["person"]}
    assert "behaviors" not in client.get("/api/v1/config-revisions/effective", headers=admin).json()["effective_config"]

    now = datetime.now(UTC)
    snapshot = f"behaviors/{occurrence_id}/snapshot.jpg"
    clip = f"behaviors/{occurrence_id}/clip.mp4"
    item = {
        "schema_version":"1.0.0", "kind":"long_presence", "lifecycle":"start", "sequence":1,
        "occurrence_id":str(occurrence_id),"camera_id":str(camera_id),"camera_session_id":str(session_id),"roi_id":None,
        "subject_key":f"{session_id}:3", "person_track_ids":[f"{session_id}:3"],"vehicle_track_id":None,"group_id":None,
        "present_since":(now-timedelta(seconds=60)).isoformat(),"started_at":now.isoformat(),"last_observed_at":now.isoformat(),
        "ended_at":None,"end_reason":None,"observed_duration_ms":60000,"risk_level":"HIGH",
        "config_checksum":"a"*64,"media":{"snapshot_path":snapshot,"clip_path":None},
    }
    endpoint = f"/api/v1/behavior-occurrences/{occurrence_id}"
    ingestion = BehaviorIngestion()
    redis = Redis.from_url(test_redis_url, decode_responses=True, protocol=2)
    consumer = RedisBehaviorConsumer(redis, f"test-behavior-{occurrence_id}", "tests", "pytest", session_factory)
    try:
        for payload in (item, item, {"invalid": True}):
            await redis.xadd(consumer.stream, {"payload": json.dumps(payload)})
        polling = asyncio.create_task(consumer.run())
        try:
            async with asyncio.timeout(10):
                while True:
                    if polling.done():
                        polling.result()
                    if await redis.xlen(f"{consumer.stream}:rejected"):
                        if (await redis.xpending(consumer.stream, consumer.group))["pending"] == 0:
                            break
                    await asyncio.sleep(0.02)
        finally:
            polling.cancel()
            with suppress(asyncio.CancelledError):
                await polling
    finally:
        await redis.aclose()
    with session_factory.begin() as session:
        assert session.scalar(select(func.count(BehaviorOccurrence.id))) == 1
        assert session.scalar(select(func.count(AlertDelivery.id))) == 1
    settings = client.app.state.settings.model_copy(update={"media_root": tmp_path})
    client.app.state.settings = settings
    policy = load_alert_policy()
    dispatcher = AlertDispatcher(session_factory, SimpleNamespace(eval=lambda *_:0), settings, policy)
    worker = DeliveryWorker(session_factory, policy)
    assert worker.run_once(dispatcher.send)
    assert not worker.run_once(dispatcher.send)
    with session_factory.begin() as session:
        assert session.scalar(select(AlertDelivery.status)) == "sent"

    assert client.get(endpoint).status_code == 401
    result = client.get("/api/v1/behavior-occurrences", headers=guard).json()["items"]
    assert len(result) == 1 and result[0]["occurrence_id"] == str(occurrence_id)
    response = client.patch(endpoint+"/handling", headers=guard, json={"handling_status":"false_alarm","note":"Test"})
    assert response.status_code == 200 and response.json()["handling_status"] == "false_alarm"
    with session_factory.begin() as session:
        assert session.scalar(select(BehaviorHandlingTransition.note)) == "Test"
        last = (now+timedelta(seconds=5)).isoformat()
        ingestion.ingest(session,{**item,"lifecycle":"end","sequence":3,"last_observed_at":last,"ended_at":last,
                                  "end_reason":"source_ended","observed_duration_ms":65000,
                                  "media":{"snapshot_path":snapshot,"clip_path":clip}})
        ingestion.ingest(session,{**item,"lifecycle":"update","sequence":2})
        expire_stale_behaviors(session)
    assert client.get(endpoint,headers=guard).json()["observed_duration_ms"] == 65000
    (tmp_path/clip).parent.mkdir(parents=True)
    (tmp_path/clip).write_bytes(b"fake mp4 data")
    assert client.get(endpoint+"/media/clip",headers={**guard,"Range":"bytes=0-3"}).status_code == 206


def test_v2_image_rejects_stale_session_and_sequence(client, session_factory, tmp_path):
    camera_id, session_id = uuid4(), uuid4()
    with session_factory.begin() as session:
        session.add(User(username="live-guard", role="user", password_hash=hash_password("behavior-password"), is_active=True))
        session.add(Camera(public_id=camera_id, name="Camera test", source_type="file", source_uri="samples/test.mp4", enabled=True))
    access = client.post("/api/v1/auth/token",json={"username":"live-guard","password":"behavior-password"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {access}"}
    client.app.state.settings = client.app.state.settings.model_copy(update={"media_root":tmp_path})
    path = f"live-v2/{camera_id}/1.jpg"
    image = tmp_path / path
    image.parent.mkdir(parents=True)
    marker = f"{session_id}:65".encode("ascii")
    image.write_bytes(b"\xff\xd8\xff\xfe"+(len(marker)+2).to_bytes(2,"big")+marker+b"\xff\xd9")
    payload = {"schema_version":"2.0.0","camera_id":str(camera_id),"camera_session_id":str(session_id),
               "frame_sequence":65,"captured_at":datetime.now(UTC).isoformat(),"source":{"width":640,"height":480},
               "image_path":path,"objects":[],"behaviors":[]}
    client.app.state.live_redis = SimpleNamespace(get=lambda _:json.dumps(payload))
    origin = f"/api/v1/cameras/{camera_id}/live-frame-v2"
    response = client.get(origin,headers=headers)
    assert response.status_code==200, response.text
    assert client.get(origin+f"/image?frame_sequence=65&camera_session_id={session_id}",headers=headers).status_code==200
    assert client.get(origin+f"/image?frame_sequence=65&camera_session_id={uuid4()}",headers=headers).status_code==404
    assert client.get(origin+f"/image?frame_sequence=1&camera_session_id={session_id}",headers=headers).status_code==404
