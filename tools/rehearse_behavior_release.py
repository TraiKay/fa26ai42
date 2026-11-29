"""Exercise the D5-to-e15 migration using a fresh, isolated Compose project."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4

from prepare_alerts_rollout import ROOT, SOURCE, write_backup


OLD = "d14e20261126"
NEW = "e15e20261128"
HISTORY = {"behavior_occurrences", "behavior_handling_transitions"}
LINK = "behavior_occurrence_id"
STREAM = "security-events-v1:behavior-transition"
SOURCE_SERVICES = ("postgres", "redis", "backend", "frontend", "ai-worker",
                   "event-consumer", "config-exporter", "alert-worker")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def docker(*args, **kwargs):
    return subprocess.run(["docker", *map(str, args)], capture_output=True, **kwargs)


def output(result, label):
    require(result.returncode == 0, f"{label} failed: {result.stderr.decode('utf-8', errors='replace')}")
    return result.stdout.decode("utf-8").strip()


def sql(container, query, database="fa26ai42"):
    return output(docker("exec", container, "psql", "-X", "-U", "fa26ai42", "-d",
                         database, "-qAt", "-v", "ON_ERROR_STOP=1", "-c", query), "psql")


def fingerprint(container, database="fa26ai42"):
    columns = {}
    for line in sql(container, """
        SELECT c.table_name || ':' || c.column_name
        FROM information_schema.columns AS c
        JOIN information_schema.tables USING (table_schema, table_name)
        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
              AND c.table_name <> 'alembic_version'
        ORDER BY c.table_name, c.ordinal_position
    """, database).splitlines():
        table, column = line.split(":")
        require(re.fullmatch(r"[a-z_][a-z_0-9]*", table), "Unexpected table identifier")
        columns.setdefault(table, []).append(column)
    records = {}
    for table, names in columns.items():
        projection = "to_jsonb(r)"
        if table == "alert_deliveries" and LINK in names:
            projection += f" - '{LINK}'"
            names.remove(LINK)
        count, checksum = sql(container, f"""
            SET TIME ZONE 'UTC';
            SELECT count(*), md5(coalesce(string_agg(digest, '' ORDER BY digest), ''))
            FROM (SELECT md5(({projection})::text) AS digest FROM public.{table} AS r) AS rows
        """, database).split("|")
        records[table] = {"rows": int(count), "columns": names, "md5": checksum}
    return records


def source_state():
    result = docker("inspect", "--format",
                    "{{.Id}} {{.Image}} {{.State.StartedAt}} {{.State.Health.Status}}",
                    *(f"fa26ai42-wall-preview-{service}-1" for service in SOURCE_SERVICES))
    return dict(zip(SOURCE_SERVICES, output(result, "Source inventory").splitlines(), strict=True))


def request(origin, path, *, token=None, body=None, method="GET", status=200):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    try:
        response = urlopen(Request(f"{origin}/api/v1{path}", data, headers, method=method), timeout=10)
    except HTTPError as error:
        require(error.code == status, f"{method} {path}: expected {status}, got {error.code}")
        return None
    with response:
        require(response.status == status, f"{method} {path}: expected {status}, got {response.status}")
        return json.load(response)


def wait_for_behavior(origin, endpoint, token, expected):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        page = request(origin, endpoint, token=token)
        if page["items"] and page["items"][0]["status"] == expected:
            return page["items"][0]
        time.sleep(0.3)
    raise RuntimeError(f"Transition not received: {expected}")


def legacy_responses(origin, paths, token):
    responses = []
    for path in paths:
        response = request(origin, path, token=token)
        responses.append(response)
        if not isinstance(response, dict):
            continue
        # Compare the linked page because reissuing a cursor also refreshes its signed expiry.
        cursor = response.pop("next_cursor", None)
        response.pop("as_of", None)
        if cursor:
            separator = "&" if "?" in path else "?"
            next_page = request(origin, f"{path}{separator}cursor={quote(cursor, safe='')}", token=token)
            responses[-1] = (response, next_page["items"], bool(next_page.get("next_cursor")))
    return responses


def check_live(origin, cameras, token, *, timeout=90):
    enabled = [camera["public_id"] for camera in cameras if camera["enabled"]]
    require(enabled, "No enabled camera to check")
    deadline = time.monotonic() + timeout
    observed = {}
    advanced = set()
    headers = {"Authorization": f"Bearer {token}"}
    while time.monotonic() < deadline and len(advanced) < len(enabled):
        for camera in set(enabled) - advanced:
            endpoint = f"{origin}/api/v1/cameras/{camera}/live-frame-v2"
            with urlopen(Request(endpoint, headers=headers), timeout=10) as response:
                if response.status == 204:
                    continue
                frame = json.load(response)
            session, sequence = frame["camera_session_id"], frame["frame_sequence"]
            url = f"{endpoint}/image?camera_session_id={session}&frame_sequence={sequence}"
            try:
                with urlopen(Request(url, headers=headers), timeout=10) as response:
                    image = response.read()
            except HTTPError as error:
                if error.code == 404:
                    continue
                raise
            marker = f"{session}:{sequence}".encode("ascii")
            prefix = b"\xff\xd8\xff\xfe" + (len(marker) + 2).to_bytes(2, "big") + marker
            require(image.startswith(prefix) and image.endswith(b"\xff\xd9"),
                    "Live v2 image does not match the frame")
            previous = observed.get(camera)
            if previous and previous[0] == session and previous[1] < sequence:
                advanced.add(camera)
            observed[camera] = (session, sequence)
        if len(advanced) < len(enabled):
            time.sleep(0.5)
    require(len(advanced) == len(enabled),
            f"Matched JPEG v2 and advancing sequence on {len(advanced)}/{len(enabled)} cameras")
    return len(advanced)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-folder", type=Path)
    args = parser.parse_args()
    release = args.release_folder.resolve() if args.release_folder else None
    run_id = uuid4().hex[:10]
    project = f"fa26ai42-behavior-rehearsal-{run_id}"
    postgres, redis = f"{project}-postgres-1", f"{project}-redis-1"
    folder = ROOT / "infra/.runtime/behavior-rehearsal" / run_id
    folder.mkdir(parents=True, exist_ok=False)
    print(f"Rehearsal artifacts: {folder}", flush=True)
    preview = Path((ROOT / "infra/.runtime/behavior-ui-current.txt").read_text(encoding="utf-8-sig").strip())
    preview_id = json.loads((preview / "preview.json").read_text(encoding="utf-8-sig"))["id"]
    bundle = ROOT / "frontend/.runtime/behavior-ui" / preview_id
    candidates = list(bundle.glob("dist-overlay-labels-*"))
    require(len(candidates) == 1 and (candidates[0] / "index.html").is_file(), "Missing verified 6C bundle")
    dist = candidates[0]
    if release:
        manifest = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
        dist = ROOT / manifest["bundle"]
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    settings = {
        "WEB_PORT": str(port),
        "BEHAVIOR_LIVE_DIST": "./" + dist.relative_to(ROOT).as_posix(),
        "DATABASE_PASSWORD": secrets.token_hex(24),
        "JWT_SECRET": secrets.token_hex(32),
        "BOOTSTRAP_ADMIN_USERNAME": f"rehearsal-{run_id}",
        "BOOTSTRAP_ADMIN_PASSWORD": secrets.token_hex(24),
    }
    env_file = folder / "rehearsal-private.env"
    env_file.write_text("".join(f"{key}={value}\n" for key, value in settings.items()), encoding="ascii")
    command = ("compose", "--project-directory", ROOT, "-p", project, "--env-file", env_file,
               "-f", ROOT / "compose.yaml", "-f", ROOT / "infra/behavior-live-preview.yaml")
    if release:
        command = command[:-2] + ("-f", ROOT / "infra/preview-camera-wall.yaml",
                                  "-f", release / "overlay-candidate.yaml")

    def compose(*args):
        return docker(*command, *args, env={**os.environ, **settings})

    def migrate(label, *args, expected_error=None):
        result = compose("run", "-T", "--no-deps", "--pull", "never", "--name",
                         f"{project}-{label}", "migrate", "alembic", "-c", "alembic.ini", *args)
        (folder / f"{label}-private.log").write_bytes(result.stdout + result.stderr)
        if expected_error:
            require(result.returncode != 0 and expected_error.encode() in result.stderr,
                    f"{label} did not reject downgrade as expected")
        else:
            require(result.returncode == 0, f"{label} failed, see its private log")

    def revision(container=postgres):
        return sql(container, "SELECT version_num FROM alembic_version")

    source = source_state()
    require(all(state.endswith(" healthy") for state in source.values()), "Source services are not healthy")
    require(revision(SOURCE) == OLD, "Unexpected source schema")
    archive = folder / "d5-private.dump"
    backup = write_backup(archive)
    print("PASS consistent read-only D5 dump", flush=True)

    flags = ("--no-build", "--pull", "never", "--wait", "--wait-timeout", "120")
    output(compose("up", "-d", *flags, "postgres", "redis"), "Isolated database and Redis")
    require(sql(postgres, "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'") == "0",
            "Restore target is not empty")
    with archive.open("rb") as dump:
        output(docker("exec", "-i", postgres, "pg_restore", "-U", "fa26ai42", "-d", "fa26ai42",
                      "--no-owner", "--no-privileges", "--exit-on-error", "--single-transaction",
                      stdin=dump), "Isolated restore")
    before = fingerprint(postgres)
    require(revision() == OLD and before["events"]["rows"] > 0, "D5 restore failed verification")

    migrate("upgrade", "upgrade", NEW)
    migrate("check", "check")
    after = fingerprint(postgres)
    require(revision() == NEW and set(after) == set(before) | HISTORY
            and all(after[table] == data for table, data in before.items())
            and all(after[table]["rows"] == 0 for table in HISTORY), "Migration changed D5 data")
    migrate("empty-downgrade", "downgrade", OLD)
    require(revision() == OLD and fingerprint(postgres) == before, "Empty downgrade did not reproduce D5")
    migrate("reupgrade", "upgrade", NEW)
    require(revision() == NEW and fingerprint(postgres) == after, "Reupgrade differs")
    print("PASS exact original table fingerprints through upgrade / downgrade / reupgrade", flush=True)

    output(compose("up", "-d", *flags, "frontend", "event-consumer", "config-exporter"), "Isolated API stack")
    token = request(origin, "/auth/token", method="POST", body={
        "username": settings["BOOTSTRAP_ADMIN_USERNAME"], "password": settings["BOOTSTRAP_ADMIN_PASSWORD"]
    })["access_token"]
    request(origin, "/behavior-occurrences", status=401)
    cameras = request(origin, "/cameras", token=token)
    camera = next(item for item in cameras if item["enabled"])
    legacy_paths = ["/events?limit=1", "/events/groups?chip=all&limit=1", "/events/counts",
                    "/config-revisions/effective", "/cameras"]
    group = request(origin, legacy_paths[1], token=token)["items"][0]["group_id"]
    legacy_paths.extend((f"/events/groups/{group}", f"/events/groups/{group}/events?limit=1"))
    legacy = legacy_responses(origin, legacy_paths, token)
    behavior_config = request(origin, "/config-revisions/behaviors?scope=global", token=token)
    require(behavior_config["effective_config"]["presence"]["threshold_seconds"] > 0, "Behavior config unreadable")

    now = datetime.now(UTC)
    occurrence_id, session_id = str(uuid4()), str(uuid4())
    track = f"{session_id}:3"
    camera_id = camera["public_id"]
    start = {
        "schema_version": "1.0.0", "kind": "long_presence", "lifecycle": "start", "sequence": 1,
        "occurrence_id": occurrence_id, "camera_id": camera_id, "camera_session_id": session_id,
        "roi_id": None, "subject_key": track, "person_track_ids": [track], "vehicle_track_id": None,
        "group_id": None, "present_since": (now - timedelta(seconds=60)).isoformat(),
        "started_at": now.isoformat(), "last_observed_at": now.isoformat(), "ended_at": None,
        "end_reason": None, "observed_duration_ms": 60000, "risk_level": "HIGH",
        "config_checksum": "a" * 64, "media": {"snapshot_path": None, "clip_path": None},
    }
    list_path = f"/behavior-occurrences?camera_id={camera_id}&kind=long_presence"
    detail_path = f"/behavior-occurrences/{occurrence_id}"
    for _ in range(2):
        output(docker("exec", "-i", redis, "redis-cli", "-e", "-x", "XADD", STREAM, "*", "payload",
                      input=json.dumps(start).encode()), "Start transition")
    active = wait_for_behavior(origin, list_path, token, "active")
    require(active["occurrence_id"] == occurrence_id and active["person_track_ids"] == [track]
            and active["camera_name"] == camera["name"], "Behavior identity changed")
    ended_at = (now + timedelta(seconds=1)).isoformat()
    end = dict(start, lifecycle="end", sequence=2, last_observed_at=ended_at, ended_at=ended_at,
               end_reason="source_ended", observed_duration_ms=61000)
    output(docker("exec", "-i", redis, "redis-cli", "-e", "-x", "XADD", STREAM, "*", "payload",
                  input=json.dumps(end).encode()), "End transition")
    ended = wait_for_behavior(origin, list_path, token, "ended")
    require(ended["observed_duration_ms"] == 61000, "End duration differs")
    handled = request(origin, detail_path + "/handling", token=token, method="PATCH",
                      body={"handling_status": "false_alarm", "note": "Isolated rehearsal"})
    require(handled["handling_status"] == "false_alarm", "Behavior handling failed")
    require(sql(postgres, "SELECT count(*) FROM behavior_occurrences") == "1"
            and sql(postgres, "SELECT count(*) FROM behavior_handling_transitions") == "1",
            "Unexpected behavior history count")

    populated = fingerprint(postgres)
    migrate("populated-downgrade", "downgrade", OLD,
            expected_error="Cannot downgrade while behavior history exists")
    require(revision() == NEW and fingerprint(postgres) == populated
            and request(origin, detail_path, token=token) == handled, "Failed downgrade modified the clone")
    for path, previous, current in zip(legacy_paths, legacy, legacy_responses(origin, legacy_paths, token), strict=True):
        require(current == previous, f"Behavior writes changed the D5 API result for {path}")
    live_cameras = 0
    if release:
        require(all(camera["source_type"] == "file" for camera in cameras if camera["enabled"]),
                "Only file sources are permitted in the isolated rehearsal")
        output(compose("up", "-d", *flags, "ai-worker"), "Isolated AI worker")
        live_cameras = check_live(origin, cameras, token)
        actual_image = output(docker("inspect", "--format", "{{.Image}}", f"{project}-backend-1"), "Candidate image")
        require(actual_image == manifest["backend_image_id"], "Candidate backend image mismatch")
        print(f"PASS candidate worker advanced exact JPEG v2 on {live_cameras} sources", flush=True)
    require(source_state() == source and revision(SOURCE) == OLD, "Source state drifted during rehearsal")
    print("PASS old APIs, Redis start/end, handling and populated downgrade guard", flush=True)

    report = {
        "run": run_id, "project": project, "origin": origin, "backup": backup,
        "source_revision": OLD, "clone_revision": NEW, "source_containers_unchanged": True,
        "legacy_tables": before, "new_tables": {table: populated[table]["rows"] for table in HISTORY},
        "legacy_apis_checked": len(legacy_paths), "cameras": len(cameras),
        "enabled_cameras": sum(item["enabled"] for item in cameras),
        "live_cameras_checked": live_cameras,
        "clean_round_trip": True, "populated_downgrade_blocked": True,
        "bundle_index_sha256": sha256((dist / "index.html").read_bytes()).hexdigest(),
    }
    services = ("frontend", "backend", "event-consumer", "config-exporter", "redis", "postgres")
    if release:
        services = ("ai-worker", *services)
    output(compose("stop", *services),
           "Stop isolated services")
    (folder / "result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if release:
        (release / "candidate-test.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"PASS rehearsal complete: {folder / 'result.json'}", flush=True)


if __name__ == "__main__":
    main()
