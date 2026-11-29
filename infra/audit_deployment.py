"""Read-only acceptance checks, executed over stdin inside a test container."""

import argparse
import hashlib
import json
import time
from pathlib import Path


def audit_backend() -> dict:
    from redis import Redis
    from sqlalchemy import select
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory
    from fa26ai42_backend.db import create_database_engine, create_session_factory
    from fa26ai42_backend.event_ingestion import EventIngestionService, default_event_schema_path
    from fa26ai42_backend.models import AlertDelivery, Event, EventTransition
    from fa26ai42_backend.settings import get_settings

    settings = get_settings()
    engine = create_database_engine(settings)
    sessions = create_session_factory(engine)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    validator = EventIngestionService(default_event_schema_path())
    try:
        with engine.connect() as connection:
            revision = MigrationContext.configure(connection).get_current_revision()
        assert revision == ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
        # Wait for EOF transitions and the asynchronous consumer/alert worker.
        deadline = time.monotonic() + 120
        previous_frames = None
        stable_since = time.monotonic()
        while True:
            with sessions() as session:
                events = session.scalars(select(Event)).all()
                deliveries = session.scalars(select(AlertDelivery)).all()
                complete = (events and deliveries and all(item.status == "ended" for item in events)
                            and all(item.status == "sent" for item in deliveries))
            keys = sorted(redis.scan_iter(match=f"{settings.redis_live_frame_prefix}:*"))
            frames = tuple(redis.mget(keys)) if keys else ()
            if frames != previous_frames:
                stable_since = time.monotonic()
                previous_frames = frames
            if complete and frames and time.monotonic() - stable_since >= 3:
                break
            if time.monotonic() >= deadline:
                raise AssertionError("Events or deliveries did not finish")
            time.sleep(1)
        entries = redis.xrange(settings.redis_event_stream)
        assert entries
        for _, fields in entries:
            validator.validate(json.loads(fields["payload"]))
        assert redis.xpending(settings.redis_event_stream, settings.redis_event_consumer_group)["pending"] == 0
        root = Path("/workspace/media").resolve()
        with sessions() as session:
            transitions = session.scalars(select(EventTransition)).all()
            assert len(transitions) == len(entries)
            debounce_values = set()
            for event in events:
                lifecycle = {item.lifecycle for item in transitions if item.event_id == event.id}
                assert {"start", "end"} <= lifecycle
                assert sum(item.event_id == event.id for item in deliveries) == 1
                for relative in (event.snapshot_path, event.clip_path):
                    assert relative
                    path = (root / relative).resolve()
                    assert path.is_relative_to(root) and path.is_file() and path.stat().st_size > 0
                digest = event.event_metadata["attributes"]["config_snapshot_sha256"]
                content = (root / "config-snapshots" / f"{digest}.json").read_bytes()
                assert hashlib.sha256(content).hexdigest() == digest
                debounce_values.add(json.loads(content)["events"]["timing"]["debounce_seconds"])
        return {"component": "backend", "migration": revision, "events_ended": len(events),
                "transitions": len(transitions), "redis_messages": len(entries), "pending": 0,
                "deliveries_sent": len(deliveries), "media_and_config_hashes": "passed",
                "applied_debounce_seconds": sorted(debounce_values)}
    finally:
        redis.close()
        engine.dispose()


def audit_ai() -> dict:
    import cv2
    import torch
    import ultralytics

    assert torch.cuda.is_available()
    assert (torch.ones(2, device="cuda") + 1).cpu().tolist() == [2.0, 2.0]
    clips = list(Path("/workspace/media/events").rglob("*.mp4"))
    assert clips
    for path in clips:
        capture = cv2.VideoCapture(str(path))
        try:
            assert capture.read()[0], "Unreadable evidence clip"
        finally:
            capture.release()
    model_hash = hashlib.sha256(Path("/workspace/models/yolov10n.pt").read_bytes()).hexdigest()
    assert model_hash == "4efeedea5e4c349f8a131ff4f8897c75d06d934c2e465503d0afe88d16b467ae"
    return {"component": "ai", "torch": torch.__version__, "ultralytics": ultralytics.__version__,
            "gpu": torch.cuda.get_device_name(0), "readable_clips": len(clips), "model_sha256": model_hash}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("component", choices=("backend", "ai"))
    component = parser.parse_args().component
    print(json.dumps(audit_backend() if component == "backend" else audit_ai(), sort_keys=True))
