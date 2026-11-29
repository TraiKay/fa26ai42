"""Package and activate API/config3 with an approved, verified history reset.

prepare and rehearse do not change either deployment. activate requires all app
services stopped and a completed reset receipt for that same target. It never
silently restores or starts the old release after a failed migration.
"""
from __future__ import annotations

import argparse
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import time
from urllib.request import Request, urlopen
from uuid import uuid4

import reset_alert_history as history


ROOT = history.ROOT
PARENT = ROOT / "infra/.runtime/individual-alerts-release"
BASE_IMAGE = "fa26ai42-behavior-backend:20261129-eb0b7e71ed"
BASE_ID = "sha256:7d8d148317dd221c46f02e42cab89bd99097608fab8f7c3906728b3d60fc2459"
AI_IMAGE = "fa26ai42-task04-policy:20261126"
AI_ID = "sha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f"
MODEL_SHA = "a57ea97558a90704b173e9b3f67bc5df960d37257b0e25c3ec05ce90acd538bc"
BACKEND_SERVICES = ("migrate", "backend", "event-consumer", "config-exporter", "alert-worker")
ENV_FILES = {"main": ROOT / "infra/.runtime/wall-preview.env",
             "trial": ROOT / "infra/.runtime/behavior-rule-check/6c3442cd07/test-private.env"}
FLAGS = ("--no-deps", "--no-build", "--pull", "never")
require, run, read, write = history.require, history.run, history.read, history.write


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def tree(path):
    return {item.relative_to(path).as_posix(): digest(item) for item in sorted(Path(path).rglob("*"))
            if item.is_file() and "__pycache__" not in item.parts and item.suffix != ".pyc"}


def workspace_path(value):
    path = Path(value).resolve()
    require(path.is_relative_to(ROOT.resolve()), "Path must remain inside reuse_project")
    return path


def release_directory(identifier):
    require(bool(re.fullmatch(r"[a-f0-9]{32}", identifier)), "Invalid release run")
    return PARENT / identifier


def image_id(tag):
    return run(["docker", "image", "inspect", tag, "--format", "{{.Id}}"]).decode().strip()


def current_files(target):
    project = history.TARGETS[target][0]
    value = history.inspect(project + "-frontend-1")
    names = value["Config"]["Labels"]["com.docker.compose.project.config_files"].split(",")
    files = [workspace_path(name) for name in names]
    require(files[:2] == [ROOT / "compose.yaml", ROOT / "infra/preview-camera-wall.yaml"], "Unexpected base Compose chain")
    require(all(path.is_file() for path in files), "An active Compose file is missing")
    return files


def compose_args(target, files, *arguments):
    require(target in history.TARGETS and ENV_FILES[target].is_file(), "Unknown target or missing private env")
    args = ["docker", "compose", "--project-directory", str(ROOT), "--env-file", str(ENV_FILES[target]),
            "-p", history.TARGETS[target][0]]
    for file in files:
        args.extend(["-f", str(workspace_path(file))])
    return [*args, *map(str, arguments)]


def configured(target, files):
    # The parsed configuration contains secrets: return only in memory.
    return json.loads(run(compose_args(target, files, "config", "--format", "json")))["services"]


def relative(path):
    return "./" + Path(path).relative_to(ROOT).as_posix()


def overlay_definition(folder, target, image, current_ai):
    origin = "http://127.0.0.1:" + history.TARGETS[target][1]
    services = {name: {"image": image, "environment": {"DASHBOARD_PUBLIC_BASE_URL": origin}}
                for name in BACKEND_SERVICES}
    mounts = [relative(folder / "worker-app") + ":/workspace/ai-worker/app:ro",
              relative(folder / "config") + ":/workspace/config:ro"]
    for mount in current_ai.get("volumes", []):
        destination = mount["target"]
        if destination.startswith("/workspace/ai-worker/app/"):
            inside = destination.removeprefix("/workspace/ai-worker/app/")
            file = folder / "worker-app" / inside
            require(file.is_file(), "Nested AI override is not represented in latest snapshot")
            mounts.append(relative(file) + ":" + destination + ":ro")
    services["ai-worker"] = {"image": AI_IMAGE, "volumes": mounts,
                             "environment": {"ENABLE_BEHAVIOR_TRACKING": "1", "ENABLE_BEHAVIOR_OUTPUT": "1"}}
    services["frontend"] = {"volumes": [relative(folder / "frontend") + ":/usr/share/nginx/html:ro"]}
    return {"services": services}


def verify_config_delta(before, after, target, image):
    for service in ("postgres", "redis"):
        require(before[service] == after[service], "Storage service configuration changed: " + service)
    require(before["frontend"]["ports"] == after["frontend"]["ports"], "Frontend binding changed")
    for service in BACKEND_SERVICES:
        left, right = before[service], after[service]
        require(right["image"] == image, "Wrong backend image")
        expected = {**left.get("environment", {}),
                    "DASHBOARD_PUBLIC_BASE_URL": "http://127.0.0.1:" + history.TARGETS[target][1]}
        require(right["environment"] == expected, "Unexpected backend environment change: " + service)
        require(right.get("volumes") == left.get("volumes"), "Backend media mount changed")
    before_mounts = {mount["target"]: mount for mount in before["ai-worker"]["volumes"]}
    after_mounts = {mount["target"]: mount for mount in after["ai-worker"]["volumes"]}
    require(set(before_mounts) == set(after_mounts), "AI mount targets changed")
    for destination, mount in before_mounts.items():
        if destination != "/workspace/config" and not destination.startswith("/workspace/ai-worker/app"):
            require(after_mounts[destination] == mount, "A video/model/media mount changed")
    require(before["ai-worker"].get("environment") == after["ai-worker"].get("environment"),
            "Unexpected AI environment change")


def prepare(bundle):
    bundle = workspace_path(bundle)
    require((bundle / "index.html").is_file(), "Verified frontend bundle is not present")
    require(image_id(BASE_IMAGE) == BASE_ID and image_id(AI_IMAGE) == AI_ID, "Pinned base image drift")
    require(digest(ROOT / "models/yolov10n.pt") == MODEL_SHA, "Supplied model changed")
    identifier = uuid4().hex
    folder = release_directory(identifier)
    folder.mkdir(parents=True, exist_ok=False)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(ROOT / "ai-worker/app", folder / "worker-app", ignore=ignore)
    shutil.copytree(ROOT / "config", folder / "config", ignore=ignore)
    shutil.copytree(bundle, folder / "frontend")
    require(json.loads((folder / "config/events.yaml").read_text(encoding="utf-8"))["schema_version"] == "3.0.0",
            "Packaged event configuration is not version 3")
    context = folder / "build-context"
    for source in ("backend/src", "backend/scripts", "backend/migrations", "docs/contracts", "config"):
        shutil.copytree(ROOT / source, context / source, ignore=ignore)
    for source in ("backend/alembic.ini", "backend/pyproject.toml", "backend/uv.lock", "infra/refresh-alerts-backend.Dockerfile"):
        destination = context / source
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / source, destination)
    image = "fa26ai42-individual-alerts-backend:20261129-" + identifier[:10]
    result = subprocess.run(["docker", "build", "--pull=false", "--network=none", "--build-arg",
                             "BACKEND_RUNTIME_IMAGE=" + BASE_IMAGE, "-f", str(context / "infra/refresh-alerts-backend.Dockerfile"),
                             "-t", image, str(context)], capture_output=True)
    (folder / "build-private.log").write_bytes(result.stdout + result.stderr)
    require(result.returncode == 0, "Offline source-only image build failed; inspect private build log")
    run(["docker", "run", "--name", "fa26ai42-ia-package-check-" + identifier[:10], "--network", "none",
         "-e", "JWT_SECRET=" + "individual-alerts-package-test-key-" * 2, image, "python", "-c",
         "from fa26ai42_backend.main import create_app; print('Package import passed')"])
    targets = {}
    for target in history.TARGETS:
        state = history.inventory(target)
        files = current_files(target)
        before = configured(target, files)
        overlay = folder / ("overlay-" + target + ".yaml")
        write(overlay, overlay_definition(folder, target, image, before["ai-worker"]))
        after = configured(target, [*files, overlay])
        verify_config_delta(before, after, target, image)
        targets[target] = {"project": history.TARGETS[target][0], "origin": "http://127.0.0.1:" + history.TARGETS[target][1],
                           "inventory_before": state, "compose_files": [str(path) for path in files],
                           "compose_hashes": {str(path): digest(path) for path in files},
                           "overlay": str(overlay), "overlay_sha256": digest(overlay), "state": "prepared"}
    manifest = {"run": identifier, "created_at": datetime.now(UTC).isoformat(), "backend_image": image,
                "backend_id": image_id(image), "backend_base": BASE_IMAGE, "backend_base_id": BASE_ID,
                "ai_image": AI_IMAGE, "ai_id": AI_ID, "model_sha256": MODEL_SHA,
                "frontend_files": tree(folder / "frontend"), "worker_files": tree(folder / "worker-app"),
                "config_files": tree(folder / "config"), "build_context_files": tree(context), "targets": targets}
    write(folder / "manifest.json", manifest)
    with (ROOT / "requirement.txt").open("a", encoding="utf-8") as stream:
        stream.write("\n# Individual-alerts package: offline source-only refresh, dependencies unchanged\n"
                     + "individual_alerts_backend_image=" + image + ";" + manifest["backend_id"] + "\n"
                     + "individual_alerts_backend_base=" + BASE_IMAGE + ";" + BASE_ID + "\n"
                     + "individual_alerts_ai_image=" + AI_IMAGE + ";" + AI_ID + "\n")
    print("PASS immutable package prepared: " + str(folder / "manifest.json"))
    return manifest


def load_package(identifier):
    folder = release_directory(identifier)
    manifest = read(folder / "manifest.json")
    require(manifest["run"] == identifier and image_id(manifest["backend_image"]) == manifest["backend_id"],
            "Release image drift")
    require(image_id(AI_IMAGE) == AI_ID and digest(ROOT / "models/yolov10n.pt") == MODEL_SHA, "AI image/model drift")
    for name, key in (("frontend", "frontend_files"), ("worker-app", "worker_files"),
                      ("config", "config_files"), ("build-context", "build_context_files")):
        require(tree(folder / name) == manifest[key], "Packaged file drift: " + name)
    for target in manifest["targets"].values():
        require(digest(target["overlay"]) == target["overlay_sha256"], "Overlay drift")
        require(all(digest(path) == value for path, value in target["compose_hashes"].items()), "Source Compose file drift")
    return folder, manifest


def compose(folder, manifest, target, label, *arguments):
    config = manifest["targets"][target]
    files = [*config["compose_files"], config["overlay"]]
    if config.get("promotion_overlay"):
        require(digest(config["promotion_overlay"]) == config["promotion_overlay_sha256"], "Promotion overlay drift")
        files.append(config["promotion_overlay"])
    result = subprocess.run(compose_args(target, files, *arguments), capture_output=True)
    (folder / (target + "-" + label + "-private.log")).write_bytes(result.stdout + result.stderr)
    require(result.returncode == 0, "Release operation failed: " + label + "; inspect private log, do not resume old writers")
    return result.stdout


def conversion_code(apply=False, checksum=None):
    return """import json
from sqlalchemy import select
from fa26ai42_backend.settings import get_settings
from fa26ai42_backend.db import create_database_engine,create_session_factory
from fa26ai42_backend.models import User
from fa26ai42_backend.config_conversion_v3 import plan_conversion,apply_conversion
engine=create_database_engine(get_settings())
with create_session_factory(engine).begin() as session:
 plan=plan_conversion(session)
 assert not plan['blockers'], 'Config conversion blockers require review'
 result={'plan_checksum':plan['plan_checksum'],'items':len(plan['items']),'blockers':plan['blockers']}
""" + (" actor=session.scalar(select(User).where(User.role=='admin',User.is_active,User.deleted_at.is_(None)).order_by(User.id))\n"
           + " assert actor is not None, 'Admin missing'\n"
           + " result['created_revisions']=apply_conversion(session,actor.id," + repr(checksum) + ")\n" if apply else "") + "print(json.dumps(result))\nengine.dispose()\n"


def activate(target, identifier, reset_run):
    folder, manifest = load_package(identifier)
    proof = read(folder / "rehearsal.json")
    require(proof["status"] == "passed" and proof["run"] == identifier
            and proof["backend_id"] == manifest["backend_id"] and proof["source_deployments_unchanged"],
            "Exact candidate must pass both clone rehearsals before activation")
    state = history.inventory(target, idle=True)
    for service, original in manifest["targets"][target]["inventory_before"].items():
        require(state[service]["id"] == original["id"] and state[service]["image"] == original["image"],
                "Deployment inventory changed since package preparation")
    receipt = read(history.run_directory(reset_run) / "manifest.json")
    require(receipt["target"] == target and receipt["state"] == "completed" and receipt["restore_verified"],
            "Completed reset/backup receipt for this target is required")
    project = history.TARGETS[target][0]
    postgres = project + "-postgres-1"
    current = history.fingerprint(postgres)
    require(current == receipt["after_fingerprints"], "Data changed after completed reset")
    compose(folder, manifest, target, "upgrade", "run", "-T", "--no-deps", "--pull", "never", "--name",
            project + "-ia-upgrade-" + identifier[:10], "migrate", "alembic", "upgrade", "head")
    compose(folder, manifest, target, "check", "run", "-T", "--no-deps", "--pull", "never", "--name",
            project + "-ia-check-" + identifier[:10], "migrate", "alembic", "check")
    plan_data = compose(folder, manifest, target, "config-plan", "run", "-T", "--no-deps", "--pull", "never", "--name",
                        project + "-ia-plan-" + identifier[:10], "migrate", "python", "-c", conversion_code())
    plan = json.loads(plan_data)
    compose(folder, manifest, target, "config-apply", "run", "-T", "--no-deps", "--pull", "never", "--name",
            project + "-ia-config-" + identifier[:10], "migrate", "python", "-c", conversion_code(True, plan["plan_checksum"]))
    changed = history.fingerprint(postgres)
    require(all(changed[name] == current[name] for name in history.PROTECTED - {"config_revisions", "alembic_version"}),
            "Camera, ROI, user or channel data changed during activation")
    require(all(changed[name]["rows"] == 0 for name in history.HISTORY), "New history appeared before producers resumed")
    require(history.sql(postgres, "SELECT version_num FROM alembic_version") == "f16e20261129", "Wrong migration head")
    require(history.sql(postgres, "SELECT count(*) FROM config_revisions WHERE is_active AND config_version<>'3.0.0'") == "0",
            "An active configuration remains on the old cooldown")
    compose(folder, manifest, target, "start-api-consumers", "up", "-d", *FLAGS, "--wait", "--wait-timeout", "180",
            "backend", "config-exporter", "event-consumer")
    for attempt in range(20):
        raw = run(["docker", "exec", project + "-redis-1", "redis-cli", "--raw", "GET", "worker-runtime-v1"])
        try:
            runtime = json.loads(raw)
            if all(row["config_version"] == "3.0.0" for row in runtime["overrides"]):
                break
        except (ValueError, KeyError, TypeError):
            pass
        time.sleep(1)
    else:
        raise RuntimeError("Exporter has not published config3; AI remains stopped")
    compose(folder, manifest, target, "start-ai", "up", "-d", *FLAGS, "--wait", "--wait-timeout", "240", "ai-worker")
    services = ["frontend", "alert-worker"]
    compose(folder, manifest, target, "start-ui-alerts", "up", "-d", *FLAGS, "--wait", "--wait-timeout", "180", *services)
    manifest["targets"][target].update(state="activated", activated_at=datetime.now(UTC).isoformat(),
                                       reset_run=reset_run, config_conversion=plan)
    write(folder / "manifest.json", manifest)
    write(PARENT / ("current-" + target + ".json"), {"run": identifier, "target": target,
          "manifest": str(folder / "manifest.json"), "overlay": manifest["targets"][target]["overlay"]})
    print("PASS activated " + target + "; run verify and browser/video acceptance")


def token_inside(container):
    return run(["docker", "exec", container, "python", "-c", """from sqlalchemy import select
from fa26ai42_backend.settings import get_settings
from fa26ai42_backend.db import create_database_engine,create_session_factory
from fa26ai42_backend.models import User
from fa26ai42_backend.security import AccessTokenSubject,create_access_token
s=get_settings(); e=create_database_engine(s)
with create_session_factory(e)() as db:
 u=db.scalar(select(User).where(User.role=='admin',User.is_active,User.deleted_at.is_(None)).order_by(User.id))
 assert u is not None
 print(create_access_token(AccessTokenSubject(public_id=u.public_id,username=u.username,role=u.role),s))
e.dispose()"""]).decode().strip()


def rehearse(identifier):
    """Test the exact image against fresh reset clones of each deployment."""
    folder, manifest = load_package(identifier)
    original_states = {target: history.inventory(target) for target in history.TARGETS}
    results = {}
    password = run(["docker", "exec", history.TEST_POSTGRES, "printenv", "POSTGRES_PASSWORD"]).decode().strip()
    for index, target in enumerate(history.TARGETS):
        project = history.TARGETS[target][0]
        suffix = uuid4().hex
        database = "fa26ai42_ia_release_" + suffix
        require(bool(re.fullmatch(r"fa26ai42_ia_release_[a-f0-9]{32}", database)), "Clone database name guard")
        archive = run(["docker", "exec", project + "-postgres-1", "pg_dump", "-U", "fa26ai42", "-d", "fa26ai42",
                       "-Fc", "--no-owner", "--no-acl"])
        (folder / (target + "-rehearsal-private.dump")).write_bytes(archive)
        run(["docker", "exec", history.TEST_POSTGRES, "createdb", "-U", "fa26ai42_test", "--template=template0", database])
        run(["docker", "exec", "-i", history.TEST_POSTGRES, "pg_restore", "-U", "fa26ai42_test", "-d", database,
             "--no-owner", "--no-acl", "--exit-on-error", "--single-transaction"], data=archive)
        options = {"database": database, "user": "fa26ai42_test"}
        before = history.fingerprint(history.TEST_POSTGRES, **options)
        history.validate_references(history.TEST_POSTGRES, **options)
        history.sql(history.TEST_POSTGRES, history.truncate_statement(), **options)
        env = folder / (target + "-rehearsal-private.env")
        env.write_text("DATABASE_HOST=127.0.0.1\nDATABASE_PORT=5432\nDATABASE_NAME=" + database
                       + "\nDATABASE_USER=fa26ai42_test\nDATABASE_PASSWORD=" + password
                       + "\nJWT_SECRET=" + secrets.token_urlsafe(40)
                       + "\nDASHBOARD_PUBLIC_BASE_URL=" + manifest["targets"][target]["origin"] + "\n", encoding="utf-8")
        container = "fa26ai42-ia-release-rehearsal-" + target + "-" + suffix[:10]
        port = 8071 + index
        bootstrap = """from alembic import command
from alembic.config import Config
command.upgrade(Config('alembic.ini'),'head')
command.check(Config('alembic.ini'))
from sqlalchemy import select
from fa26ai42_backend.settings import get_settings
from fa26ai42_backend.db import create_database_engine,create_session_factory
from fa26ai42_backend.models import User
from fa26ai42_backend.config_conversion_v3 import plan_conversion,apply_conversion
e=create_database_engine(get_settings())
with create_session_factory(e).begin() as db:
 p=plan_conversion(db); assert not p['blockers']
 u=db.scalar(select(User).where(User.role=='admin',User.is_active,User.deleted_at.is_(None)).order_by(User.id))
 assert u is not None
 apply_conversion(db,u.id,p['plan_checksum'])
e.dispose()
import uvicorn
""" + "uvicorn.run('fa26ai42_backend.asgi:app',host='127.0.0.1',port=" + str(port) + ")"
        run(["docker", "run", "-d", "--name", container, "--network", "container:" + history.TEST_POSTGRES,
             "--env-file", env, manifest["backend_image"], "python", "-c", bootstrap])
        try:
            for attempt in range(50):
                probe = subprocess.run(["docker", "exec", container, "python", "-c",
                                       "from urllib.request import urlopen;urlopen('http://127.0.0.1:"
                                       + str(port) + "/health',timeout=2)"], capture_output=True)
                if probe.returncode == 0:
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("Candidate clone API did not start; inspect its retained container logs")
            token = token_inside(container)
            probe_code = """import json
from urllib.request import Request,urlopen
""" + "origin='http://127.0.0.1:" + str(port) + "'\ntoken=" + repr(token) + "\n" + """def get(path):
 with urlopen(Request(origin+'/api/v1'+path,headers={'Authorization':'Bearer '+token}),timeout=10) as r:
  return json.load(r)
counts=get('/alerts/counts?chip=all'); page=get('/alerts?chip=all'); config=get('/config-revisions/effective')
assert counts['all']==0 and page['items']==[] and page['next_cursor'] is None
assert config['config_version']=='3.0.0'
print(json.dumps({'counts':counts,'camera_count':len(get('/cameras')),'config_version':config['config_version']}))
"""
            api = json.loads(run(["docker", "exec", container, "python", "-c", probe_code]))
            after = history.fingerprint(history.TEST_POSTGRES, **options)
            require(all(after[name] == before[name] for name in history.PROTECTED - {"config_revisions", "alembic_version"}),
                    "Clone camera/ROI/user/channel fingerprint changed")
            require(all(after[name]["rows"] == 0 for name in history.HISTORY), "Clone history is not empty")
            results[target] = {"database": database, "container": container, "api": api,
                               "protected_before": {name: before[name] for name in history.PROTECTED},
                               "protected_after": {name: after[name] for name in history.PROTECTED},
                               "old_alerts_removed_on_clone": before["events"]["rows"] + before["behavior_occurrences"]["rows"]}
        finally:
            logs = subprocess.run(["docker", "logs", container], capture_output=True)
            (folder / (target + "-rehearsal-private.log")).write_bytes(logs.stdout + logs.stderr)
            run(["docker", "stop", "-t", "15", container])
    require(all(history.inventory(target) == original_states[target] for target in history.TARGETS),
            "Source deployment inventory changed during clone rehearsal")
    proof = {"status": "passed", "checked_at": datetime.now(UTC).isoformat(), "run": identifier,
             "backend_image": manifest["backend_image"], "backend_id": manifest["backend_id"],
             "targets": results, "source_deployments_unchanged": True, "external_messages_sent": 0}
    write(folder / "rehearsal.json", proof)
    print("PASS exact candidate image on both fresh reset clones: " + str(folder / "rehearsal.json"))


def verify(target, identifier):
    folder, manifest = load_package(identifier)
    value = manifest["targets"][target]
    require(value["state"] == "activated", "This target has not been activated")
    state = history.inventory(target)
    for service in state:
        raw = history.inspect(history.TARGETS[target][0] + "-" + service + "-1")
        require(raw["State"]["Running"] and raw["State"].get("Health", {}).get("Status") == "healthy", "Unhealthy service: " + service)
    require(state["backend"]["image"] == manifest["backend_id"] and state["ai-worker"]["image"] == AI_ID,
            "Wrong deployed image")
    origin = value["origin"]
    with urlopen(origin + "/live", timeout=15) as response:
        require(sha256(response.read()).hexdigest() == value.get("promoted_frontend_sha256",manifest["frontend_files"]["index.html"]), "Wrong frontend bundle")
    token = token_inside(history.TARGETS[target][0] + "-backend-1")
    def get(path):
        with urlopen(Request(origin + "/api/v1" + path, headers={"Authorization": "Bearer " + token}), timeout=15) as response:
            return json.load(response)
    counts = get("/alerts/counts?chip=all")
    page = get("/alerts?chip=all&limit=100")
    require(len({(row["subject_type"], row["subject_id"]) for row in page["items"]}) == len(page["items"]), "Duplicate alert subject")
    cameras = get("/cameras")
    require(get("/config-revisions/effective")["config_version"] == "3.0.0", "Wrong effective config version")
    result = {"status": "passed", "checked_at": datetime.now(UTC).isoformat(), "target": target,
              "origin": origin, "healthy_services": len(state), "backend_id": manifest["backend_id"],
              "frontend_sha256": manifest["frontend_files"]["index.html"], "camera_count": len(cameras),
              "counts": counts, "first_page_count": len(page["items"]), "reset_run": value["reset_run"],
              "new_record_video_and_browser_acceptance": "Required separately; this verifies deployment/API metadata"}
    write(folder / (target + "-verification-" + uuid4().hex[:8] + ".json"), result)
    print("PASS deployment/API verification " + target + "; alerts=" + str(counts["all"]))



def start_current(target, identifier):
    folder, manifest = load_package(identifier)
    require(manifest["targets"][target]["state"] == "activated", "Target is not on this release")
    project=history.TARGETS[target][0]
    require(history.sql(project+"-postgres-1", "SELECT version_num FROM alembic_version") == "f16e20261129", "Unexpected DB revision")
    compose(folder,manifest,target,"resume-current","up","-d",*FLAGS,"--wait","--wait-timeout","240",
            "backend","event-consumer","config-exporter","ai-worker","alert-worker","frontend")
    print("PASS started the currently deployed immutable release: "+target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "rehearse", "activate", "verify", "start"))
    parser.add_argument("--bundle", default=str(ROOT / "frontend/.runtime/individual-alerts-20261129"))
    parser.add_argument("--target", choices=tuple(history.TARGETS))
    parser.add_argument("--run")
    parser.add_argument("--reset-run")
    parser.add_argument("--approved-deploy", action="store_true")
    args = parser.parse_args()
    if args.phase == "prepare":
        prepare(args.bundle)
        return
    if args.phase == "rehearse":
        require(args.run is not None, "--run is required")
        rehearse(args.run)
        return
    require(args.target is not None and args.run is not None, "--target and --run are required")
    if args.phase == "start":
        start_current(args.target,args.run)
    elif args.phase == "activate":
        require(args.approved_deploy and args.reset_run is not None, "Approved deployment and completed reset run required")
        activate(args.target, args.run, args.reset_run)
    else:
        verify(args.target, args.run)


if __name__ == "__main__":
    main()
