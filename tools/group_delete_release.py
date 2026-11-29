"""D5 fixed-target release. Explicit phases, retained archives, no cleanup or event deletion.

Host phases use existing local Docker images and the fixed 18082 project only.
Database phases run inside the candidate image, in the source PostgreSQL network namespace.
"""
from __future__ import annotations

import argparse
from datetime import UTC,datetime
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time
import traceback
import uuid
from urllib.request import Request,urlopen

from group_delete_release_guard import require_source,require_quiesced,require_backup,require_preserved

ROOT=Path(__file__).resolve().parents[1]
PROJECT="fa26ai42-wall-preview"
SOURCE=PROJECT+"-postgres-1"
TEST="fa26ai42-task65a-postgres"
OLD="a13e20261125"
NEW="d14e20261126"
BASE="sha256:ed6d6378440da913955e6b7e5baa17d5ca5d4ae4197c2dcee584cbdff41c08b6"
SERVICES=("backend","frontend","event-consumer","config-exporter","alert-worker","ai-worker")


def read(path):return json.loads(path.read_text(encoding="utf-8-sig"))
def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def docker(*args):return subprocess.check_output(["docker",*map(str,args)],stderr=subprocess.PIPE,text=True,encoding="utf-8").strip()
def logged(folder,name,*args):
    with (folder/(name+"-private.log")).open("ab") as log:
        subprocess.run(list(map(str,args)),stdout=log,stderr=log,check=True)
def compose(overlay):return ["docker","compose","-p",PROJECT,"--env-file",str(ROOT/"infra/.runtime/wall-preview.env"),"-f",str(ROOT/"compose.yaml"),"-f",str(ROOT/"infra/preview-camera-wall.yaml"),"-f",str(overlay)]
def sql(query):return docker("exec",SOURCE,"psql","-U","fa26ai42","-d","fa26ai42","-Atc",query)
def envfile(path,values):
    with path.open("x",encoding="utf-8",newline="\n") as target:
        for key,value in values.items():
            if "\n" in str(value) or "\r" in str(value):raise ValueError("Multiline environment value")
            target.write(f"{key}={value}\n")
def folder_current():
    parent=(ROOT/"infra/.runtime/group-delete-release").resolve()
    folder=Path((parent/"current.txt").read_text(encoding="utf-8-sig").strip()).resolve()
    if folder.parent!=parent:raise ValueError("Release folder outside fixed workspace")
    return folder
def states():
    items=json.loads(docker("inspect",*[f"{PROJECT}-{name}-1" for name in SERVICES]))
    return {name:item["State"]["Running"] for name,item in zip(SERVICES,items)}
def groups():return json.loads(docker("exec",PROJECT+"-redis-1","redis-cli","--json","XINFO","GROUPS","security-events-v1"))


def snapshot(engine,shapes=None):
    """Hash ALL original columns/rows of ALL public application tables, without exporting values."""
    from sqlalchemy import inspect,text
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection,connection.begin():
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")
        connection.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")
        inspector=inspect(connection)
        tables=sorted(set(inspector.get_table_names(schema="public"))-{ "alembic_version" })
        if shapes is None:
            shapes={table:{"columns":[c["name"] for c in inspector.get_columns(table,schema="public")],
                           "primary_key":inspector.get_pk_constraint(table,schema="public")["constrained_columns"]} for table in tables}
        if set(tables)!=set(shapes):raise ValueError("Application table set changed")
        quote=engine.dialect.identifier_preparer.quote
        result={}
        for table,shape in shapes.items():
            columns=",".join(quote(c) for c in shape["columns"])
            order=",".join(quote(c) for c in shape["primary_key"]) or "CAST(row_to_json(t) AS text)"
            digest=hashlib.sha256();count=0
            for row in connection.execution_options(stream_results=True).execute(text(f'SELECT {columns} FROM public.{quote(table)} t ORDER BY {order}')).mappings():
                digest.update(json.dumps(dict(row),sort_keys=True,default=str,separators=(",",":")).encode());digest.update(b"\n");count+=1
            result[table]={"rows":count,"sha256":digest.hexdigest()}
        revision=connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
    return {"shapes":shapes,"rows":result,"revision":revision}


def locked(folder):
    manifest=read(folder/"manifest.json")
    if not manifest["approval_keep_media"]:raise ValueError("Owner approval missing")
    if docker("image","inspect",manifest["candidate_tag"],"--format","{{.Id}}")!=manifest["candidate_id"]:raise ValueError("Candidate image drift")
    if sha(ROOT/manifest["bundle"]/"index.html")!=manifest["bundle_sha256"]:raise ValueError("Bundle drift")
    if any(sha(ROOT/manifest["bundle"]/path)!=value for path,value in manifest["bundle_files"].items()):raise ValueError("Bundle asset drift")
    return manifest


def prepare():
    d4=read(ROOT/"docs-ai/designs/group-delete-d4-20261126-results.json")
    d2=read(ROOT/"docs-ai/designs/group-delete-d2-20261126-results.json")
    if not d4["D4_passed"]:raise ValueError("D4 must pass first")
    for path,expected in {**d4["source_sha256"],**d2["source_hashes"]}.items():
        if sha(ROOT/path)!=expected:raise ValueError("Tested source changed")
    if sql("SELECT version_num FROM alembic_version")!=OLD:raise ValueError("Unexpected source revision")
    if sql("SELECT count(*) FROM alert_channels")!="0":raise ValueError("Review external channels before restarting sender")
    run_id=datetime.now(UTC).strftime("%Y%m%d%H%M%S")+"_"+uuid.uuid4().hex[:8]
    folder=ROOT/"infra/.runtime/group-delete-release"/run_id;folder.mkdir(parents=True,exist_ok=False)
    pointer=folder.parent/"current.txt"
    if pointer.exists():shutil.copyfile(pointer,folder/"previous-current.txt")
    pointer.write_text(str(folder),encoding="utf-8")
    source=json.loads(docker("inspect",*[f"{PROJECT}-{s}-1" for s in (*SERVICES,"postgres","redis")]))
    if any(not c["State"]["Running"] or c["State"].get("Health",{}).get("Status")!="healthy" for c in source):raise ValueError("Source must be healthy before preparation")
    original={s:c["Image"] for s,c in zip((*SERVICES,"postgres","redis"),source)}
    if original["backend"]!=BASE:raise ValueError("Base image changed")
    active=ROOT/"infra/alerts-release.yaml";shutil.copyfile(active,folder/"overlay-before.yaml")
    current=ROOT/"infra/.runtime/frontend-release-current.json"
    shutil.copyfile(current,folder/"frontend-release-before.json")
    cfg=json.loads(docker(*compose(active)[1:],"config","--format","json"))
    environment={key:str(value) for key,value in cfg["services"]["migrate"]["environment"].items()}
    liveenv=dict(item.split("=",1) for item in source[0]["Config"]["Env"])
    for key in ("DATABASE_HOST","DATABASE_PORT","DATABASE_NAME","DATABASE_USER","DATABASE_PASSWORD","JWT_SECRET"):
        if environment[key]!=liveenv[key]:raise ValueError("Critical environment changed")
    request=Request("http://127.0.0.1:18082/api/v1/auth/token",data=json.dumps({"username":environment["BOOTSTRAP_ADMIN_USERNAME"],"password":environment["BOOTSTRAP_ADMIN_PASSWORD"]}).encode(),headers={"Content-Type":"application/json"})
    with urlopen(request,timeout=15) as response:
        if not json.load(response)["access_token"]:raise ValueError("Existing login not verified")
    environment.update(DATABASE_HOST="127.0.0.1",GROUP_DELETE_APPROVED="keep_media",GROUP_DELETE_RUN_ID=run_id)
    envfile(folder/"source-private.env",environment)
    bundle=f"frontend/.runtime/group-delete-release-{run_id}"
    shutil.copytree(ROOT/d4["candidate_bundle"]["directory"],ROOT/bundle)
    if sha(ROOT/bundle/"index.html")!=d4["candidate_bundle"]["index_sha256"]:raise ValueError("Candidate bundle mismatch")
    tag="fa26ai42-group-delete-backend:d5-"+run_id.replace("_","-")
    logged(folder,"image-build","docker","build","--pull=false","--network=none","--build-arg","BACKEND_RUNTIME_IMAGE=fa26ai42-alerts-backend:20261126","-f",ROOT/"infra/refresh-alerts-backend.Dockerfile","-t",tag,ROOT)
    if docker("image","inspect","fa26ai42-alerts-backend:20261126","--format","{{.Id}}")!=BASE:raise ValueError("Base image drifted during build")
    image=docker("image","inspect",tag,"--format","{{.Id}}")
    proposal=folder/"overlay-candidate.yaml"
    # Compose resolves relative bind paths against the FIRST compose file in ROOT.
    content=active.read_text(encoding="utf-8").replace("fa26ai42-alerts-backend:20261126",tag).replace("./frontend/.runtime/config-values-dist-20261126","./"+bundle)
    proposal.write_text(content,encoding="utf-8")
    logged(folder,"compose-quiet",*compose(proposal),"config","--quiet")
    manifest={"run_id":run_id,"project":PROJECT,"approval_keep_media":True,"source_revision":OLD,"target_revision":NEW,
              "candidate_tag":tag,"candidate_id":image,"base_id":BASE,"original_images":original,"bundle":bundle,
              "bundle_sha256":sha(ROOT/bundle/"index.html"),"overlay_before_sha256":sha(active),"proposal_sha256":sha(proposal),
              "bundle_files":{str(p.relative_to(ROOT/bundle)).replace("\\","/"):sha(p) for p in (ROOT/bundle).rglob("*") if p.is_file()},
              "D4_bundle_sha256":d4["candidate_bundle"]["index_sha256"],"existing_credentials_verified":True,"media_volume":"fa26ai42-wall-preview_media"}
    write(folder/"manifest.json",manifest)
    with (ROOT/"requirement.txt").open("a",encoding="utf-8") as inventory:
        inventory.write(f"\n# D5 candidate prepared; not deployed or verified until rehearsal\ngroup_delete_d5_candidate_tag={tag}\ngroup_delete_d5_candidate_id={image}\ngroup_delete_d5_base_id={BASE}\ngroup_delete_d5_candidate_bundle={bundle}\n")
    print("PASS prepared pinned offline D5 candidate:",folder,flush=True)


def restore(folder,label):
    from prepare_alerts_rollout import write_backup,create_and_restore
    from sqlalchemy import create_engine
    from sqlalchemy.engine import URL
    manifest=locked(folder)
    archive=folder/(label+"-private.dump");proof=write_backup(archive)
    target=f"/tmp/group-delete-{label}-{manifest['run_id']}.dump"
    docker("start",TEST,"fa26ai42-task65a-redis")
    docker("cp",archive,TEST+":"+target)
    name="fa26ai42_rollout_"+("clone_" if label=="rehearsal" else "restore_")+manifest["run_id"]
    create_and_restore(name,target)
    password=docker("exec",TEST,"printenv","POSTGRES_PASSWORD")
    engine=create_engine(URL.create("postgresql+psycopg",username="fa26ai42_test",password=password,host="127.0.0.1",port=55432,database=name))
    return manifest,proof,name,password,engine


def container_db(folder,phase):
    manifest=locked(folder)
    logged(folder,phase,"docker","run","--name",f"group-delete-{phase}-{manifest['run_id']}","--network","container:"+SOURCE,
           "--env-file",folder/"source-private.env","--mount",f"type=bind,source={ROOT/'tools'},target=/release-tools,readonly",
           "--mount",f"type=bind,source={folder},target=/release","--entrypoint","python",manifest["candidate_tag"],"/release-tools/group_delete_release.py",phase,"--folder","/release")


def rehearse(folder):
    manifest,backup,name,password,engine=restore(folder,"rehearsal")
    try:
        before=snapshot(engine)
        if before["revision"]!=OLD:raise ValueError("Rehearsal backup revision differs")
        environment=dict(APP_ENV="test",DATABASE_HOST="127.0.0.1",DATABASE_PORT="5432",DATABASE_NAME=name,DATABASE_USER="fa26ai42_test",DATABASE_PASSWORD=password,JWT_SECRET=secrets.token_urlsafe(32),REDIS_HOST="host.docker.internal",REDIS_PORT="56379",REDIS_DATABASE="12",MEDIA_ROOT="/workspace/media",REDIS_DASHBOARD_EVENT_STREAM="group-delete-d5-"+manifest["run_id"])
        envfile(folder/"clone-private.env",environment)
        for action,args in (("upgrade",["upgrade",NEW]),("check",["check"])):
            logged(folder,"clone-"+action,"docker","run","--name",f"group-delete-clone-{action}-{manifest['run_id']}","--network","container:"+TEST,"--env-file",folder/"clone-private.env","--entrypoint","python",manifest["candidate_tag"],"-m","alembic","-c","alembic.ini",*args)
        after=snapshot(engine,before["shapes"]);require_preserved(before["rows"],after["rows"])
        if after["revision"]!=NEW:raise ValueError("Candidate migration did not reach approved revision")
        write(folder/"rehearsal.json",{"backup":backup,"database":name,"before":before,"after":after,"all_original_rows_and_columns_preserved":True,"candidate_image":manifest["candidate_id"]})
    finally:engine.dispose()
    print("PASS restored production-sized clone; candidate migration preserves every original column/row",flush=True)


def quiesce(folder):
    manifest=locked(folder)
    if not (folder/"rehearsal-api.json").exists():raise ValueError("Candidate Docker API rehearsal must pass first")
    if sql("SELECT version_num FROM alembic_version")!=OLD:raise ValueError("Unexpected source revision")
    for names in (("ai-worker",),("config-exporter","alert-worker")):
        docker("stop","-t","60",*[f"{PROJECT}-{name}-1" for name in names])
    for _ in range(90):
        current=groups()
        if current and all(g.get("pending")==0 and g.get("lag")==0 for g in current):break
        time.sleep(1)
    else:raise ValueError("Consumer did not drain; preserve pending messages")
    docker("stop","-t","60",*[f"{PROJECT}-{name}-1" for name in ("frontend","backend","event-consumer")])
    require_quiesced(states(),groups())
    container_db(folder,"inspect-source")
    manifest,backup,name,password,engine=restore(folder,"fresh")
    try:
        before=read(folder/"source-before.json");restored=snapshot(engine,before["shapes"])
        require_preserved(before["rows"],restored["rows"])
        if restored["revision"]!=OLD:raise ValueError("Fresh restore revision mismatch")
        proof={"run_id":manifest["run_id"],"project":PROJECT,"writers_quiesced":True,"independent_restore_verified":True,"sha256":backup["sha256"],"bytes":backup["bytes"],"database":name,"baseline":restored}
        write(folder/"backup-verified.json",proof)
    finally:engine.dispose()
    print("PASS writers stopped, consumer drained, fresh backup independently restored and fingerprinted",flush=True)


def database_phase(folder,upgrade):
    from sqlalchemy import create_engine
    from fa26ai42_backend.settings import Settings
    manifest=read(folder/"manifest.json");require_source(os.environ,manifest["run_id"])
    engine=create_engine(Settings(_env_file=None).database_url)
    try:
        if not upgrade:
            before=snapshot(engine)
            if before["revision"]!=OLD:raise ValueError("Source revision differs")
            write(folder/"source-before.json",before);return
        proof=read(folder/"backup-verified.json");require_backup(proof,manifest["run_id"],sha(folder/"fresh-private.dump"))
        before=snapshot(engine,proof["baseline"]["shapes"]);require_preserved(proof["baseline"]["rows"],before["rows"])
        if before["revision"] not in (OLD,NEW):raise ValueError("Unapproved revision")
        for name,args in (("upgrade",["upgrade",NEW]),("check",["check"])):
            logged(folder,"source-alembic-"+name,sys.executable,"-m","alembic","-c","alembic.ini",*args)
        after=snapshot(engine,proof["baseline"]["shapes"]);require_preserved(proof["baseline"]["rows"],after["rows"])
        with engine.connect() as connection:
            deleted=connection.exec_driver_sql("SELECT count(*) FROM event_groups WHERE deleted_at IS NOT NULL OR deleted_by_user_id IS NOT NULL").scalar_one()
        if after["revision"]!=NEW or deleted:raise ValueError("Schema/audit mismatch after migration")
        write(folder/"source-schema-report.json",{"revision":NEW,"all_original_rows_and_columns_preserved":True,"deleted_groups":0,"rows":after["rows"],"backup_sha256":proof["sha256"]})
    finally:engine.dispose()


def upgrade(folder):
    manifest=locked(folder);require_quiesced(states(),groups())
    require_backup(read(folder/"backup-verified.json"),manifest["run_id"],sha(folder/"fresh-private.dump"))
    container_db(folder,"upgrade-source")
    if not (folder/"source-schema-report.json").exists():raise ValueError("Migration report missing")
    print("PASS source schema upgraded; all original data and media references preserved",flush=True)


def activate(folder):
    manifest=locked(folder);require_quiesced(states(),groups())
    if read(folder/"source-schema-report.json")["revision"]!=NEW:raise ValueError("Source migration not verified")
    active=ROOT/"infra/alerts-release.yaml"
    if sha(active)!=manifest["overlay_before_sha256"] or sha(folder/"overlay-candidate.yaml")!=manifest["proposal_sha256"]:raise ValueError("Overlay drift")
    active.write_bytes((folder/"overlay-candidate.yaml").read_bytes())
    write(ROOT/"infra/.runtime/frontend-release-current.json",{"project":PROJECT,"reason":"Owner-approved D5 group soft-delete release","bundle":manifest["bundle"],"frontend_index_sha256":manifest["bundle_sha256"],"previous_bundle":read(folder/"frontend-release-before.json")["bundle"],"active_overlay":"infra/alerts-release.yaml","active_overlay_sha256":sha(active),"backend_image_id":manifest["candidate_id"],"DB_revision":NEW,"runtime_config_changed":False,"group_delete_release_run":manifest["run_id"]})
    logged(folder,"migrate-service",*compose(active),"up","--no-deps","--no-build","--pull","never","--exit-code-from","migrate","migrate")
    logged(folder,"paused-services",*compose(active),"up","-d","--no-deps","--no-build","--pull","never","--wait","--wait-timeout","180","backend","frontend")
    print("PASS candidate backend/UI active; writers still stopped pending read-only checks",flush=True)


def resume(folder):
    manifest=locked(folder)
    if not (folder/"paused-api.json").exists():raise ValueError("Paused API/UI check required")
    active=ROOT/"infra/alerts-release.yaml"
    if sha(active)!=manifest["proposal_sha256"]:raise ValueError("Active overlay drift")
    if sql("SELECT count(*) FROM alert_channels")!="0":raise ValueError("External channels changed")
    logged(folder,"resume-backend-workers",*compose(active),"up","-d","--no-deps","--no-build","--pull","never","--wait","--wait-timeout","180","config-exporter","event-consumer","alert-worker")
    logged(folder,"resume-ai",*compose(active),"up","-d","--no-deps","--no-build","--pull","never","--wait","--wait-timeout","240","ai-worker")
    print("PASS workers resumed; media volume retained",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=["prepare","rehearse","quiesce","upgrade","activate","resume","inspect-source","upgrade-source"])
    parser.add_argument("--approved-keep-media",action="store_true")
    parser.add_argument("--folder",type=Path)
    args=parser.parse_args()
    if args.phase in ("inspect-source","upgrade-source"):
        database_phase(args.folder,args.phase=="upgrade-source");return
    if not args.approved_keep_media:raise ValueError("Explicit approved release flag required")
    if args.phase=="prepare":prepare();return
    globals()[args.phase](folder_current())


if __name__=="__main__":
    try:main()
    except Exception as error:
        try:
            folder=Path("/release") if Path("/release/manifest.json").exists() else folder_current()
            with (folder/"error-private.log").open("a",encoding="utf-8") as target:traceback.print_exc(file=target)
        except Exception:pass
        print("FAILED D5 phase:",type(error).__name__,"(details in retained error-private.log)",file=sys.stderr)
        raise SystemExit(1)
