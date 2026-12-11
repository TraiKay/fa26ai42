from __future__ import annotations

import base64
import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import unquote, urlsplit
from uuid import UUID, uuid4

import uvicorn
from fastapi import Header, HTTPException
from redis import Redis
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema

from fa26ai42_backend.alert_config import load_alert_policy
from fa26ai42_backend.alert_deliveries import DeliveryWorker, SendResult
from fa26ai42_backend.behavior_ingestion import BehaviorIngestion
from fa26ai42_backend.db import Base, create_session_factory
from fa26ai42_backend.event_ingestion import EventIngestionService, expected_risk_level
from fa26ai42_backend.main import create_app
from fa26ai42_backend.models import Camera, Roi, User
from fa26ai42_backend.security import hash_password
from fa26ai42_backend.settings import Settings


ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = ROOT / "docs" / "contracts"


def example(name: str) -> dict:
    return json.loads((CONTRACTS / "examples" / name).read_text(encoding="utf-8"))


def main() -> None:
    run_id = os.environ["E2E_RUN_ID"]
    database = make_url(os.environ["TEST_DATABASE_URL"])
    redis_url = urlsplit(os.environ["TEST_REDIS_URL"])
    if (
        not re.fullmatch(r"[a-f0-9]{32}", run_id)
        or database.host != "127.0.0.1"
        or database.database != "fa26ai42_migration_test"
        or database.query
        or redis_url.hostname != "127.0.0.1"
        or redis_url.scheme != "redis"
    ):
        raise ValueError("E2E cần PostgreSQL fa26ai42_migration_test và Redis local riêng cho test")

    schema = f"browser_{run_id}"
    media_root = ROOT / "backend" / ".runtime" / schema
    settings = Settings(
        _env_file=None,
        app_env="test",
        redis_host=redis_url.hostname,
        redis_port=redis_url.port or 6379,
        redis_password=unquote(redis_url.password or ""),
        redis_database=int(redis_url.path.lstrip("/") or "0"),
        redis_dashboard_event_stream=f"{schema}:events",
        redis_live_frame_prefix=f"{schema}:live",
        sse_block_milliseconds=100,
        media_root=media_root,
        jwt_secret=token_urlsafe(32),
    )
    with Redis.from_url(settings.redis_url) as redis:
        redis.ping()
        redis.delete("storage-policy-v1", "history-reset-cutoff-v1")

    engine = create_engine(database, connect_args={"options": f"-csearch_path={schema}"})
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
        Base.metadata.create_all(connection)
    sessions = create_session_factory(engine)
    app = create_app(settings=settings, engine=engine, session_factory=sessions)
    base_rpc = app.state.media_rpc_client

    class _E2EMediaRpcClient:
        def call(self, action: str, payload: dict, *, timeout: int = 15) -> dict:
            if action == "export_roi_clip":
                src = (media_root / str(payload["source_rel_path"])).resolve()
                if not src.is_file():
                    return {"ok": False, "error": "not_found"}
                rel = f"_roi_clips_cache/{payload['subject_type']}/{payload['subject_id']}_e2e.mp4"
                dst = (media_root / rel).resolve()
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(src.read_bytes())
                return {"ok": True, "relative_path": rel}
            return base_rpc.call(action, payload, timeout=timeout)

    app.state.media_rpc_client = _E2EMediaRpcClient()

    start = example("event-start-v1.json")
    frame = example("live-frame-v1.json")
    camera_id = UUID(start["camera_id"])
    roi_id = UUID(start["roi_id"])
    with sessions.begin() as session:
        password_hash = hash_password(f"e2e-{run_id}")
        session.add_all([
            User(username="e2e-admin", role="admin", password_hash=password_hash, is_active=True),
            User(username="e2e-guard", role="user", password_hash=password_hash, is_active=True),
        ])
        camera = Camera(public_id=camera_id, name="Camera E2E", source_type="file",
                        source_uri="samples/e2e.mp4", enabled=True)
        session.add(camera)
        session.flush()
        session.add(Roi(public_id=roi_id, camera_id=camera.id, name="ROI gốc E2E", rule_type="intrusion",
                        polygon=[[0, 0], [1, 0], [1, 1]], coordinate_space={"width": 1, "height": 1, "mode": "normalized"},
                        groups_watched=["people"], groups_forbidden=[], rule_parameters={}, enabled=True))

    jpeg_path = Path(__file__).resolve().with_name("browser-test-frame.b64")
    jpeg = base64.b64decode(jpeg_path.read_text(encoding="ascii"))
    frame.update(camera_id=str(camera_id), source={"width": 16, "height": 9}, objects=[])
    frame["image_path"] = f"live/{camera_id}/latest.jpg"
    frame_file = media_root / frame["image_path"]
    frame_file.parent.mkdir(parents=True)
    frame_file.write_bytes(jpeg)
    with Redis.from_url(settings.redis_url) as redis:
        redis.set(f"{settings.redis_live_frame_prefix}:{camera_id}", json.dumps(frame), ex=int(os.environ.get("E2E_MEDIA_TTL_SECONDS", "3600")))

    ingester = EventIngestionService(CONTRACTS / "event-schema-v1.json")

    def seed_event(score: int) -> UUID:
        payload = example("event-start-v1.json")
        event_id = uuid4()
        # The initial fixture shares the same session/track shape as live metadata.
        track_id = f"{frame['camera_session_id']}:8" if score == 70 else f"e2e-{event_id}"
        payload.update(event_id=str(event_id), canonical_track_id=track_id,
                       dedup_key=f"{camera_id}:{roi_id}:intrusion:{track_id}")
        payload["risk"].update(score=score, level=expected_risk_level(score), factors={"base": score, "duration_bonus": 0})
        payload["media"]["snapshot_path"] = frame["image_path"]
        if score == 70:
            # Synthetic artifacts generated by EvidenceManager in the Linux image.
            event_dir = media_root / "events" / str(event_id)
            event_dir.mkdir(parents=True, exist_ok=True)
            for filename, encoded in (("full.jpg", "browser-test-full-frame.b64"),
                                      ("clip.mp4", "browser-test-event-clip.b64")):
                (event_dir / filename).write_bytes(base64.b64decode(
                    Path(__file__).with_name(encoded).read_text(encoding="ascii")))
            payload["media"]["clip_path"] = f"events/{event_id}/clip.mp4"
            payload["attributes"]["evidence"] = {
                "version": "1.0.0", "full_snapshot_path": f"events/{event_id}/full.jpg",
                "bbox_at_capture": {"x1": 16, "y1": 20, "x2": 51, "y2": 70},
                "source_width": 160, "source_height": 96,
                "captured_at": payload["timestamps"]["started_at"],
            }
        with sessions.begin() as session:
            ingester.ingest(session, payload)
        return event_id

    seed_event(70)
    sample_source_clip = media_root / "bussiness-test" / "xam-nhap" / "1796874882080_e2e.mp4"
    sample_source_clip.parent.mkdir(parents=True, exist_ok=True)
    sample_source_clip.write_bytes(base64.b64decode(
        Path(__file__).with_name("browser-test-event-clip.b64").read_text(encoding="ascii")))

    if os.environ.get("E2E_BEHAVIORS") == "1":
        occurrence_id = uuid4()
        at = datetime.now(UTC)
        behavior_root = f"behaviors/{occurrence_id}"
        track = f"{frame['camera_session_id']}:8"
        payload = {
            "schema_version":"1.0.0","occurrence_id":str(occurrence_id),"camera_id":str(camera_id),
            "camera_session_id":frame["camera_session_id"],"roi_id":None,"kind":"long_presence",
            "lifecycle":"start","sequence":1,"subject_key":track,"person_track_ids":[track],
            "vehicle_track_id":None,"group_id":None,"present_since":(at-timedelta(seconds=61)).isoformat(),
            "started_at":at.isoformat(),"last_observed_at":at.isoformat(),"ended_at":None,"end_reason":None,
            "observed_duration_ms":61000,"risk_level":"HIGH","config_checksum":"a"*64,
            "media":{"snapshot_path":f"{behavior_root}/snapshot.jpg","clip_path":f"{behavior_root}/clip.mp4"},
        }
        folder = media_root / behavior_root
        folder.mkdir(parents=True)
        (folder / "snapshot.jpg").write_bytes(jpeg)
        (folder / "clip.mp4").write_bytes(base64.b64decode(
            Path(__file__).with_name("browser-test-event-clip.b64").read_text(encoding="ascii")))
        with sessions.begin() as session:
            BehaviorIngestion().ingest(session, payload)
        sequence = frame["frame_sequence"]
        path = f"live-v2/{camera_id}/{sequence % 64}.jpg"
        marker = f"{frame['camera_session_id']}:{sequence}".encode("ascii")
        target = media_root / path
        target.parent.mkdir(parents=True)
        target.write_bytes(jpeg[:2]+b"\xff\xfe"+(len(marker)+2).to_bytes(2,"big")+marker+jpeg[2:])
        live_v2 = {**frame,"schema_version":"2.0.0","image_path":path,"captured_at":at.isoformat(),"behaviors":[{
            "occurrence_id":str(occurrence_id),"kind":"long_presence","roi_id":None,
            "people_count":1,"person_track_ids":[track],"vehicle_track_id":None,"group_id":None,
            "observed_duration_ms":61000,"bbox":{"x1":2,"y1":2,"x2":8,"y2":7},
        }]}
        with Redis.from_url(settings.redis_url) as redis:
            redis.set(f"{settings.redis_live_frame_prefix}-v2:{camera_id}",json.dumps(live_v2),ex=86400)

    @app.post("/_e2e/policy-event", include_in_schema=False)
    def policy_event(payload: dict, x_e2e_run: str = Header()) -> dict:
        if x_e2e_run != run_id or payload.get("camera_id") != str(camera_id) or payload.get("roi_id") != str(roi_id):
            raise HTTPException(status_code=404)
        try:
            with sessions.begin() as session:
                ingester.ingest(session, payload)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid test event") from None
        event_id = UUID(payload["event_id"])
        app.state.event_update_broker.publish(event_id)
        return {"event_id": str(event_id)}

    @app.post("/_e2e/events/{score}", include_in_schema=False)
    def publish_event(score: int, notify: bool, x_e2e_run: str = Header()) -> dict:
        if x_e2e_run != run_id or score not in (78, 79):
            raise HTTPException(status_code=404)
        event_id = seed_event(score)
        cursor = app.state.event_update_broker.publish(event_id) if notify else None
        if cursor is not None:
            with Redis.from_url(settings.redis_url) as redis:
                redis.expire(settings.redis_dashboard_event_stream, 3600)
        return {"cursor": cursor}

    @app.post("/_e2e/process-alert", include_in_schema=False)
    def process_alert(x_e2e_run: str = Header()) -> dict:
        if x_e2e_run != run_id:
            raise HTTPException(status_code=404)
        worker = DeliveryWorker(sessions, load_alert_policy())
        return {"processed": worker.run_once(lambda _claim, _timeout: SendResult.SENT)}

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["E2E_API_PORT"]), access_log=False)


if __name__ == "__main__":
    main()
