"""Read-only HTTP smoke inside the candidate image, against the rehearsal DB only."""
import importlib.metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import Request, urlopen

from sqlalchemy import create_engine, select
from fa26ai42_backend.models import User
from fa26ai42_backend.security import AccessTokenSubject, create_access_token
from fa26ai42_backend.settings import Settings


def main():
    settings = Settings(_env_file=None)
    if (settings.app_env != "test" or settings.database_host != "127.0.0.1" or settings.database_port != 5432
            or not re.fullmatch(r"fa26ai42_rollout_clone_\d{14}_[0-9a-f]{8}", settings.database_name)
            or os.environ.get("PGOPTIONS") != "-c default_transaction_read_only=on"):
        raise ValueError("Candidate smoke requires the read-only rehearsal DB")
    engine = create_engine(settings.database_url)
    try:
        with engine.connect() as connection:
            assert connection.exec_driver_sql("SHOW default_transaction_read_only").scalar() == "on"
        from sqlalchemy.orm import Session
        with Session(engine) as session:
            actor = session.scalar(select(User).where(User.role == "admin", User.is_active.is_(True), User.deleted_at.is_(None)).order_by(User.id))
            token = create_access_token(AccessTokenSubject(public_id=actor.public_id, username=actor.username, role=actor.role), settings)
    finally:
        engine.dispose()
    with Path("/tmp/alerts-candidate-api.log").open("w") as log:
        server = subprocess.Popen([sys.executable,"-m","uvicorn","fa26ai42_backend.asgi:app","--host","127.0.0.1","--port","18000","--log-level","warning","--no-access-log"], stdout=log, stderr=log)
        try:
            for _ in range(100):
                try:
                    with urlopen("http://127.0.0.1:18000/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("Candidate API not ready")

            def get(path):
                request = Request("http://127.0.0.1:18000/api/v1"+path, headers={"Authorization":f"Bearer {token}"})
                with urlopen(request, timeout=15) as response:
                    return json.load(response)
            counts, groups = get("/events/counts"), get("/events/groups?chip=all&limit=50")
            assert groups["items"]
            group = groups["items"][0]
            detail = get("/events/groups/"+group["group_id"])
            occurrences = get("/events/groups/"+group["group_id"]+"/events?limit=50")
            assert detail["group_id"] == group["group_id"] and occurrences["items"]
            effective = get("/config-revisions/effective?scope=global")
            cameras = get("/cameras")
            result = {"read_only_database":True,"API_process_started":True,"pending_event_count":counts["pending"]["event_count"],
                      "camera_count":len(cameras),"group_detail_and_occurrences":True,
                      "levels":effective["effective_config"]["risk"]["levels_by_event_type"],
                      "media_Redis_workers_not_started_or_tested":True,
                      "packages":sorted((distribution.metadata["Name"],distribution.version) for distribution in importlib.metadata.distributions())}
            print(json.dumps(result))
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
