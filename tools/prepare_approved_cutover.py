"""Lock the approved release and preserve private environment without printing secrets."""
import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import uuid
from urllib.request import Request, urlopen

from prepare_alerts_rollout import ROOT, docker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved-keep-media",action="store_true")
    if not parser.parse_args().approved_keep_media:
        parser.print_help()
        return
    release = json.loads((ROOT/"docs-ai/designs/alerts-review-20261125/rollout-preparation-results.json").read_text())
    for tag,expected in [(release["backend_candidate"]["tag"],release["backend_candidate"]["image_id"]),
                         (release["AI_candidate"]["tag"],release["AI_candidate"]["image_id"])]:
        assert docker("image","inspect","--format","{{.Id}}",tag) == expected
    index = ROOT/release["frontend_candidate"]["path"]/"index.html"
    assert hashlib.sha256(index.read_bytes()).hexdigest() == release["frontend_candidate"]["index_sha256"]
    proposal = ROOT/"infra/alerts-release.proposal.yaml"
    assert hashlib.sha256(proposal.read_bytes()).hexdigest() == "79465e9a812d00e427e987f1167883bb690f6721594f57fb11c6b089a1d9455d"
    services = ["backend","frontend","event-consumer","config-exporter","alert-worker","ai-worker","postgres","redis"]
    containers = json.loads(docker("inspect",*[f"fa26ai42-wall-preview-{name}-1" for name in services]))
    by_service = dict(zip(services,containers))
    assert all(item["State"]["Running"] for item in containers)
    assert by_service["backend"]["Image"] == release["backend_candidate"]["base_id"]
    assert by_service["ai-worker"]["Image"] == "sha256:229b44049545966635b01719eba382d09fd2be0d46e1282fdf0ed704446a737e"
    assert docker("image","inspect","--format","{{.Id}}","fa26ai42-frontend:0.1.0") == by_service["frontend"]["Image"]
    compose = ["compose","-p","fa26ai42-wall-preview","--env-file",str(ROOT/"infra/.runtime/wall-preview.env"),
               "-f",str(ROOT/"compose.yaml"),"-f",str(ROOT/"infra/preview-camera-wall.yaml"),"-f",str(proposal)]
    config = json.loads(docker(*compose,"config","--format","json"))
    current_env = dict(item.split("=",1) for item in by_service["backend"]["Config"]["Env"])
    for key in ("DATABASE_HOST","DATABASE_PORT","DATABASE_NAME","DATABASE_USER","DATABASE_PASSWORD","JWT_SECRET"):
        assert str(config["services"]["backend"]["environment"][key]) == current_env[key], "Critical environment changed"
    migration_env = {key:str(value) for key,value in config["services"]["migrate"]["environment"].items()}
    # Verify existing credentials before downtime; token remains memory-only.
    request = Request("http://127.0.0.1:18082/api/v1/auth/token",method="POST",headers={"Content-Type":"application/json"},
                      data=json.dumps({"username":migration_env["BOOTSTRAP_ADMIN_USERNAME"],"password":migration_env["BOOTSTRAP_ADMIN_PASSWORD"]}).encode())
    with urlopen(request,timeout=10) as response:
        assert json.load(response)["access_token"]
    run_id = datetime.now(UTC).strftime("%Y%m%d%H%M%S")+uuid.uuid4().hex[:8]
    folder = ROOT/"infra/.runtime/alerts-cutover"/run_id
    folder.mkdir(parents=True,exist_ok=False)
    migration_env.update(DATABASE_HOST="127.0.0.1",DATABASE_PORT="5432",ALERTS_WRITE_APPROVED="keep_media",
                         ALERTS_CUTOVER_RUN_ID=run_id,PGOPTIONS="-c default_transaction_read_only=off")
    with (folder/"source-schema-private.env").open("x",encoding="utf-8",newline="\n") as target:
        for key,value in migration_env.items():
            assert "\n" not in value and "\r" not in value
            target.write(f"{key}={value}\n")
    active = ROOT/"infra/alerts-release.yaml"
    content = proposal.read_text().replace("# Review candidate only. Not applied to fa26ai42-wall-preview by preparation tools.",
                                         "# Owner-approved release, 2026-11-26. Apply only with the verified cutover backup.")
    if active.exists():
        assert active.read_text() == content, "Active overlay differs"
    else:
        active.write_text(content,encoding="utf-8")
    manifest = {"run_id":run_id,"project":"fa26ai42-wall-preview","choice":"keep_media","approval_received":True,
                "source_login_verified":True,"critical_environment_matches":True,"active_overlay":str(active),
                "active_overlay_sha256":hashlib.sha256(active.read_bytes()).hexdigest(),
                "frontend_index_sha256":release["frontend_candidate"]["index_sha256"],
                "backend_id":release["backend_candidate"]["image_id"],"ai_id":release["AI_candidate"]["image_id"],
                "original_containers":{key:{"image":value["Image"],"started_at":value["State"]["StartedAt"]} for key,value in by_service.items()}}
    (folder/"approved-release.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    (folder.parent/"current.txt").write_text(str(folder),encoding="utf-8")
    print(f"PASS locked approved release and source login: {folder}")


if __name__ == "__main__":
    main()
