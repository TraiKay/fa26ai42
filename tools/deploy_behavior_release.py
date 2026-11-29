"""Prepare and deploy the rehearsed behavior release to the fixed 18082 Compose project."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import time
from urllib.request import urlopen
from uuid import uuid4

from prepare_alerts_rollout import ROOT, SOURCE, write_backup
from rehearse_behavior_release import (
    HISTORY, NEW, OLD, SOURCE_SERVICES, check_live, docker, fingerprint,
    output, request, require, source_state, sql,
)


PROJECT = "fa26ai42-wall-preview"
ORIGIN = "http://127.0.0.1:18082"
PARENT = ROOT / "infra/.runtime/behavior-release"
ACTIVE = ROOT / "infra/alerts-release.yaml"
WEB_ENV = ROOT / "infra/.runtime/wall-preview.env"
CURRENT_BUNDLE = ROOT / "infra/.runtime/frontend-release-current.json"
REDIS = f"{PROJECT}-redis-1"
AI_IMAGE = "fa26ai42-task04-policy:20261126"
AI_ID = "sha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f"
D5_IMAGE = "fa26ai42-group-delete-backend:d5-20261126172300-e9d49f25"
D5_ID = "sha256:cd463bf4f6e622d5201972e1a8562b7528fc5793f9e1c6416db374c3a8cd9d03"
MODEL_SHA = "a57ea97558a90704b173e9b3f67bc5df960d37257b0e25c3ec05ce90acd538bc"
SERVICES = ("ai-worker", "alert-worker", "config-exporter", "frontend", "backend", "event-consumer")
FLAGS = ("--no-deps", "--no-build", "--pull", "never")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(path):
    return {file.relative_to(path).as_posix(): digest(file) for file in sorted(path.rglob("*")) if file.is_file()}


def compose(overlay, *args):
    return docker("compose", "--project-directory", ROOT, "--env-file", WEB_ENV, "-p", PROJECT,
                  "-f", ROOT / "compose.yaml", "-f", ROOT / "infra/preview-camera-wall.yaml",
                  "-f", overlay, *args)


def logged(folder, name, result):
    (folder / f"{name}-private.log").write_bytes(result.stdout + result.stderr)
    require(result.returncode == 0, f"{name} failed; see its private log")


def image_id(tag):
    return output(docker("image", "inspect", tag, "--format", "{{.Id}}"), "Image ID")


def revision():
    return sql(SOURCE, "SELECT version_num FROM alembic_version")


def up(folder, overlay, label, *services):
    logged(folder, label, compose(overlay, "up", "-d", *FLAGS, "--wait", "--wait-timeout", "180", *services))


def configured(overlay):
    result = compose(overlay, "config", "--format", "json")
    require(result.returncode == 0, "Compose configuration failed validation")
    return json.loads(result.stdout)["services"]


def authenticate(config):
    admin = config["migrate"]["environment"]
    return request(ORIGIN, "/auth/token", method="POST", body={
        "username": admin["BOOTSTRAP_ADMIN_USERNAME"], "password": admin["BOOTSTRAP_ADMIN_PASSWORD"]
    })["access_token"]


def source_reads(token):
    cameras = request(ORIGIN, "/cameras", token=token)
    cameras = [{key: camera[key] for key in ("public_id", "name", "source_type", "enabled", "created_at")}
               for camera in cameras]
    config = request(ORIGIN, "/config-revisions/effective", token=token)
    rois = {camera["public_id"]: request(ORIGIN, f"/cameras/{camera['public_id']}/rois", token=token)
            for camera in cameras}
    return {"cameras": cameras, "config": config, "rois": rois}


def prepare():
    require(revision() == OLD and image_id(D5_IMAGE) == D5_ID and image_id(AI_IMAGE) == AI_ID
            and digest(ROOT / "models/yolov10n.pt") == MODEL_SHA, "Initial D5 or model differs")
    folders = list((ROOT / "frontend/.runtime/behavior-ui").glob("*/dist-overlay-labels-*"))
    require(len(folders) == 1, "There must be one verified 6C bundle")
    proof = read(ROOT / "infra/.runtime/behavior-rehearsal/9e8b8b1c56/result.json")
    require(digest(folders[0] / "index.html") == proof["bundle_index_sha256"], "6C bundle changed")

    run = uuid4().hex[:10]
    folder = PARENT / run
    folder.mkdir(parents=True, exist_ok=False)
    print(f"Release folder: {folder}", flush=True)
    shutil.copyfile(ACTIVE, folder / "overlay-before.yaml")
    shutil.copyfile(CURRENT_BUNDLE, folder / "frontend-before.json")
    bundle = ROOT / f"frontend/.runtime/behavior-release-{run}"
    shutil.copytree(folders[0], bundle)
    for source, name in ((ROOT / "ai-worker/app", "worker-app"), (ROOT / "config", "config")):
        shutil.copytree(source, folder / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # Retain the previously used file paths/volume while pinning the release app and config.
    backend = f"fa26ai42-behavior-backend:20261129-{run}"
    relative = folder.relative_to(ROOT).as_posix()
    overlay = folder / "overlay-candidate.yaml"
    header = "# Owner-approved behavior release. See docs/testing/behavior-release-18082.md.\nservices:\n"
    entries = "".join(f"  {service}:\n    image: {backend}\n"
                      for service in ("migrate", "backend", "event-consumer", "config-exporter", "alert-worker"))
    overlay.write_text(header + entries + f"""  ai-worker:
    image: {AI_IMAGE}
    environment:
      ENABLE_BEHAVIOR_TRACKING: "1"
      ENABLE_BEHAVIOR_OUTPUT: "1"
      OPENCV_FFMPEG_THREADS: "1"
    volumes:
      - ./{relative}/worker-app:/workspace/ai-worker/app:ro
      - ./{relative}/config:/workspace/config:ro
  frontend:
    volumes:
      - ./{bundle.relative_to(ROOT).as_posix()}:/usr/share/nginx/html:ro
""", encoding="utf-8")
    logged(folder, "candidate-build", docker(
        "build", "--pull=false", "--network=none", "--build-arg", f"BACKEND_RUNTIME_IMAGE={D5_IMAGE}",
        "-f", ROOT / "infra/refresh-alerts-backend.Dockerfile", "-t", backend, ROOT))
    config = configured(overlay)
    old_config = configured(ACTIVE)
    for service in ("postgres", "redis"):
        require(old_config[service] == config[service], f"{service} configuration differs")
    require(config["frontend"]["ports"] == old_config["frontend"]["ports"]
            and config["frontend"]["ports"][0]["published"] == "18082", "Web port differs")
    for service in ("migrate", "backend", "event-consumer", "config-exporter", "alert-worker"):
        require(old_config[service]["environment"] == config[service]["environment"],
                f"Runtime environment changed for {service}")
    manifest = {
        "run": run, "backend_tag": backend, "backend_image_id": image_id(backend), "ai_tag": AI_IMAGE,
        "ai_image_id": AI_ID, "model_sha256": MODEL_SHA, "bundle": bundle.relative_to(ROOT).as_posix(),
        "bundle_files": tree(bundle), "worker_files": tree(folder / "worker-app"),
        "configuration_files": tree(folder / "config"), "overlay_sha256": digest(overlay),
        "previous_overlay_sha256": digest(ACTIVE),
    }
    write(folder / "manifest.json", manifest)
    with (ROOT / "requirement.txt").open("a", encoding="utf-8") as inventory:
        inventory.write(f"\n# 6E candidate: offline source refresh; dependencies and lockfiles unchanged\n"
                        f"behavior_6e_backend_image={backend}\nbehavior_6e_backend_id={manifest['backend_image_id']}\n"
                        f"behavior_6e_backend_base={D5_IMAGE};{D5_ID}\nbehavior_6e_worker_image={AI_IMAGE};{AI_ID}\n")
    (PARENT / "prepared.txt").write_text(str(folder), encoding="utf-8")
    print(f"PASS candidate prepared: {manifest['backend_image_id']}", flush=True)


def assert_locked(folder, manifest):
    overlay = folder / "overlay-candidate.yaml"
    require(digest(overlay) == manifest["overlay_sha256"] and image_id(manifest["backend_tag"]) == manifest["backend_image_id"]
            and image_id(AI_IMAGE) == AI_ID and digest(ROOT / "models/yolov10n.pt") == MODEL_SHA,
            "Release image, model or overlay drift")
    for path, key in ((ROOT / manifest["bundle"], "bundle_files"), (folder / "worker-app", "worker_files"),
                      (folder / "config", "configuration_files")):
        require(tree(path) == manifest[key], f"Release files drift: {key}")
    return overlay


def assert_source_idle():
    running = output(docker("inspect", "--format", "{{.State.Running}}",
                            *(f"{PROJECT}-{service}-1" for service in SERVICES)), "Service states")
    require(all(state == "false" for state in running.splitlines()), "Source services are still running")


def caught_up(stream):
    groups = json.loads(output(docker("exec", REDIS, "redis-cli", "--json", "XINFO", "GROUPS", stream),
                               "Source consumer groups"))
    return groups and all(group["lag"] == group["pending"] == 0 for group in groups)


def migration(folder, overlay, label, *args):
    logged(folder, label, compose(overlay, "run", "-T", "--no-deps", "--pull", "never", "--name",
                                  f"{PROJECT}-behavior-{folder.name}-{label}", "migrate",
                                  "alembic", "-c", "alembic.ini", *args))


def fresh_backup(folder, candidate, baseline):
    archive = folder / "fresh-d5-private.dump"
    backup = write_backup(archive)
    project = candidate["project"]
    require(re.fullmatch(r"fa26ai42-behavior-rehearsal-[0-9a-f]{10}", project), "Backup test target refused")
    container = project + "-postgres-1"
    restore_db = "fa26ai42_behavior_fresh_" + folder.name
    output(docker("start", container), "Isolated restore container")
    try:
        for index in range(20):
            if docker("exec", container, "pg_isready", "-U", "fa26ai42").returncode == 0:
                break
            time.sleep(1)
        output(docker("exec", container, "createdb", "-U", "fa26ai42", "--template=template0", restore_db), "New restore DB")
        with archive.open("rb") as stream:
            output(docker("exec", "-i", container, "pg_restore", "-U", "fa26ai42", "-d", restore_db,
                          "--no-owner", "--no-privileges", "--exit-on-error", "--single-transaction",
                          stdin=stream), "Fresh backup restore")
        require(sql(container, "SELECT version_num FROM alembic_version", restore_db) == OLD
                and fingerprint(container, restore_db) == baseline, "Fresh backup restore differs")
    finally:
        output(docker("stop", container), "Stop isolated restore")
    return {**backup, "restore_database": restore_db, "old_tables": baseline}


def verify(folder, manifest, overlay):
    token = authenticate(configured(overlay))
    current = source_reads(token)
    require(current == read(folder / "source-definitions-private.json"), "Camera, ROI or effective config changed")
    require(revision() == NEW and all(state.endswith(" healthy") for state in source_state().values()),
            "Services unhealthy or unexpected DB revision")
    require(output(docker("inspect", "--format", "{{.Image}}", f"{PROJECT}-backend-1"), "Active backend image")
            == manifest["backend_image_id"], "Wrong active backend image")
    with urlopen(ORIGIN + "/live", timeout=10) as response:
        require(hashlib.sha256(response.read()).hexdigest() == manifest["bundle_files"]["index.html"],
                "Wrong active frontend bundle")
    cameras = check_live(ORIGIN, current["cameras"], token)
    worker = f"{PROJECT}-ai-worker-1"
    started = output(docker("inspect", "--format", "{{.State.StartedAt}}", worker), "AI start time")
    logs = docker("logs", "--since", started, worker)
    receipt = next((json.loads(line) for line in (logs.stdout + logs.stderr).decode("utf-8", "replace").splitlines()
                    if line.startswith("{") and '"model_loaded"' in line), None)
    require(receipt and receipt["sha256"] == MODEL_SHA and receipt["coord_attention_layers"] == 2,
            "New model load receipt is missing")
    groups = request(ORIGIN, "/events/groups?chip=all&limit=1", token=token)
    require(groups["items"], "D5 groups unavailable")
    behavior = request(ORIGIN, "/config-revisions/behaviors?scope=global", token=token)
    require(behavior["effective_config"]["presence"]["threshold_seconds"] > 0, "Behavior configuration unavailable")
    occurrences = request(ORIGIN, "/behavior-occurrences?limit=1", token=token)
    media_mount = output(docker("inspect", "--format",
                                '{{range .Mounts}}{{if eq .Destination "/workspace/media"}}{{.Name}}{{end}}{{end}}',
                                worker), "Worker media mount")
    require(media_mount == f"{PROJECT}_media", "Wrong media volume")
    result = {
        "source_revision": NEW, "backend_image_id": manifest["backend_image_id"], "ai_image_id": AI_ID,
        "healthy_services": len(SOURCE_SERVICES), "live_cameras_checked": cameras, "media_volume": media_mount,
        "model_sha256": MODEL_SHA, "behavior_history_present": bool(occurrences["items"]),
        "old_event_total_at_cutover": read(folder / "backup-verified.json")["old_tables"]["events"]["rows"],
    }
    write(folder / f"live-verification-{uuid4().hex[:8]}.json", result)
    print(f"PASS 18082 e15, {cameras} advancing JPEG v2 sources, 8 healthy services", flush=True)


def cutover(folder, manifest, overlay):
    candidate = read(folder / "candidate-test.json")
    require(candidate["clean_round_trip"] and candidate["populated_downgrade_blocked"]
            and candidate["live_cameras_checked"] == candidate["enabled_cameras"] > 0
            and candidate["bundle_index_sha256"] == manifest["bundle_files"]["index.html"],
            "Candidate rehearsal has not passed")
    require(revision() == OLD and digest(ACTIVE) == manifest["previous_overlay_sha256"]
            and sql(SOURCE, "SELECT count(*) FROM alert_channels") == "0", "Source D5 or channels changed")
    definitions = source_reads(authenticate(configured(ACTIVE)))
    write(folder / "source-definitions-private.json", definitions)
    before = source_state()
    require(all(state.endswith(" healthy") for state in before.values()), "Source services unhealthy")
    writes_resumed = False
    try:
        output(docker("stop", "-t", "60", *(f"{PROJECT}-{service}-1" for service in SERVICES[:3])), "Pause writers")
        for _ in range(75):
            if caught_up("security-events-v1"):
                break
            time.sleep(1)
        else:
            raise RuntimeError("Event consumer did not catch up")
        output(docker("stop", "-t", "40", *(f"{PROJECT}-{service}-1" for service in SERVICES[3:])), "Pause D5 UI and consumer")
        assert_source_idle()
        baseline = fingerprint(SOURCE)
        backup = fresh_backup(folder, candidate, baseline)
        write(folder / "backup-verified.json", backup)
        print("PASS writers paused, Redis drained, fresh backup independently restored", flush=True)
        require(revision() == OLD and digest(folder / "fresh-d5-private.dump") == backup["sha256"], "Backup/source drift")
        assert_source_idle()
        migration(folder, overlay, "upgrade", "upgrade", NEW)
        migration(folder, overlay, "check", "check")
        migrated = fingerprint(SOURCE)
        require(revision() == NEW and set(migrated) == set(baseline) | HISTORY
                and all(migrated[table] == rows for table, rows in baseline.items())
                and all(migrated[table]["rows"] == 0 for table in HISTORY), "D5 snapshot changed during migration")
        print("PASS source migrated to e15; 12 original tables preserved", flush=True)

        logged(folder, "prepare-migrate-service", compose(overlay, "up", *FLAGS, "--exit-code-from", "migrate", "migrate"))
        up(folder, overlay, "paused-web", "backend", "frontend")
        token = authenticate(configured(overlay))
        require(source_reads(token) == definitions, "Source API definitions changed")
        require(request(ORIGIN, "/events/groups?chip=all&limit=1", token=token)["items"], "No historic group")
        require(request(ORIGIN, "/behavior-occurrences?limit=1", token=token)["items"] == [], "Unexpected behavior records")
        require(sql(SOURCE, "SELECT count(*) FROM alert_channels") == "0", "Sender channels changed during maintenance")
        shutil.copyfile(overlay, ACTIVE)
        writes_resumed = True
        up(folder, ACTIVE, "resume-consumers", "alert-worker", "config-exporter", "event-consumer")
        up(folder, ACTIVE, "resume-ai", "ai-worker")
        require(all(source_state()[name] == before[name] for name in ("postgres", "redis")), "DB or Redis container restarted")
    except Exception:
        if not writes_resumed:
            if revision() == NEW:
                output(docker("stop", f"{PROJECT}-frontend-1", f"{PROJECT}-backend-1"), "Pause candidate web")
                require(sql(SOURCE, "SELECT count(*) FROM behavior_occurrences") == "0",
                        "Keep e15 because behavior history exists")
                migration(folder, overlay, "recover-downgrade", "downgrade", OLD)
            require(revision() == OLD, "Unexpected revision; restore requires review")
            recovery = folder / "overlay-before.yaml"
            up(folder, recovery, "recover-d5", *SERVICES)
            logged(folder, "recover-d5-migrate", compose(recovery, "up", *FLAGS, "--exit-code-from", "migrate", "migrate"))
        raise
    write(CURRENT_BUNDLE, {
        "project": PROJECT, "reason": "Owner-approved behavior release", "bundle": manifest["bundle"],
        "frontend_index_sha256": manifest["bundle_files"]["index.html"], "active_overlay": "infra/alerts-release.yaml",
        "active_overlay_sha256": digest(ACTIVE), "backend_image_id": manifest["backend_image_id"],
        "DB_revision": NEW, "behavior_release_run": folder.name,
    })
    verify(folder, manifest, ACTIVE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "cutover", "verify"))
    parser.add_argument("--approved-keep-media", action="store_true")
    args = parser.parse_args()
    if args.phase == "prepare":
        prepare()
        return
    folder = Path((PARENT / "prepared.txt").read_text(encoding="utf-8")).resolve()
    require(folder.parent == PARENT.resolve() and re.fullmatch("[0-9a-f]{10}", folder.name), "Invalid prepared release")
    manifest = read(folder / "manifest.json")
    overlay = assert_locked(folder, manifest)
    if args.phase == "cutover":
        require(args.approved_keep_media, "Explicit owner approval required")
        cutover(folder, manifest, overlay)
    else:
        require(digest(ACTIVE) == manifest["overlay_sha256"], "Prepared release is not active")
        verify(folder, manifest, ACTIVE)


if __name__ == "__main__":
    main()
