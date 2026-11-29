"""Read-only proof that the restarted AI process loaded this release and five sources advance."""
from __future__ import annotations
import argparse
from datetime import datetime,UTC
import hashlib
from http.client import IncompleteRead
import json
from pathlib import Path
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request,urlopen

ROOT=Path(__file__).resolve().parents[1]
PROJECT="fa26ai42-wall-preview"


def docker(*args):return subprocess.check_output(["docker",*args],text=True,encoding="utf-8",stderr=subprocess.PIPE).strip()
def read(path):return json.loads(path.read_text(encoding="utf-8-sig"))
def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--before",action="store_true");parser.add_argument("--watch-seconds",type=int,default=0);args=parser.parse_args()
    if not 0<=args.watch_seconds<=600:raise ValueError("Watch must be between0 and600 seconds")
    folder=Path((ROOT/"ai-worker/.runtime/coordattn-release-current.txt").read_text(encoding="utf-8-sig").strip())
    expected=read(folder/"run.json")["candidate_sha256"]
    private=Path((ROOT/"infra/.runtime/group-delete-release/current.txt").read_text(encoding="utf-8-sig").strip())
    env=dict(line.split("=",1) for line in (private/"source-private.env").read_text().splitlines() if line)
    base="http://127.0.0.1:18082"
    def fetch(path,token=None,data=None):
        headers={"Authorization":"Bearer "+token} if token else {}
        if data is not None:headers["Content-Type"]="application/json"
        request=Request(base+path,headers=headers,data=json.dumps(data).encode() if data is not None else None)
        try:
            with urlopen(request,timeout=15) as response:return response.status,response.read()
        except HTTPError as error:return error.code,error.read()
    status,body=fetch("/api/v1/auth/token",data={"username":env["BOOTSTRAP_ADMIN_USERNAME"],"password":env["BOOTSTRAP_ADMIN_PASSWORD"]});assert status==200
    token=json.loads(body)["access_token"]
    refreshes=0
    def authorized(path):
        nonlocal token,refreshes
        status,body=fetch(path,token)
        if status==401:
            # Long read-only watches can outlast a session. Reauthenticate once;
            # never bypass permissions or accept a failed authenticated retry.
            login_status,login_body=fetch("/api/v1/auth/token",data={"username":env["BOOTSTRAP_ADMIN_USERNAME"],"password":env["BOOTSTRAP_ADMIN_PASSWORD"]})
            assert login_status==200
            token=json.loads(login_body)["access_token"];refreshes+=1
            status,body=fetch(path,token)
        return status,body
    def get(path):
        status,body=authorized("/api/v1"+path);assert status==200,(path,status);return json.loads(body)
    cameras=get("/cameras");enabled=[camera for camera in cameras if camera["enabled"]]
    fingerprint={"cameras":[{key:c[key] for key in ("public_id","name","enabled","source_type")} for c in cameras],
                 "rois":{c["public_id"]:get(f"/cameras/{c['public_id']}/rois") for c in cameras},
                 "effective":get("/config-revisions/effective?scope=global")}
    # DTO freshness/updated_at may change outside configuration. Preserve actual ROI definitions.
    fingerprint["rois"]={camera:[{key:value for key,value in roi.items() if key not in ("created_at","updated_at")} for roi in rows] for camera,rows in fingerprint["rois"].items()}
    services=("backend","frontend","event-consumer","config-exporter","alert-worker","ai-worker","postgres","redis")
    containers=json.loads(docker("inspect",*[f"{PROJECT}-{name}-1" for name in services]))
    states={name:{"image":c["Image"],"started_at":c["State"]["StartedAt"],"healthy":c["State"].get("Health",{}).get("Status")=="healthy"} for name,c in zip(services,containers)}
    def metadata(camera):
        status,body=authorized(f"/api/v1/cameras/{camera['public_id']}/live-frame")
        return json.loads(body) if status==200 else None
    if args.before:
        write(folder/"before-restart.json",{"checked_at":datetime.now(UTC).isoformat(),"services":states,"definitions":fingerprint,
             "frames":{c["public_id"]:metadata(c) for c in enabled}})
        print("PASS restart baseline recorded; enabled cameras",len(enabled));return
    before=read(folder/"before-restart.json")
    assert before["definitions"]==fingerprint,"Camera/ROI/effective configuration changed"
    assert len(enabled)==5 and all(state["healthy"] for state in states.values())
    for name in services:
        assert states[name]["image"]==before["services"][name]["image"],"Unexpected image change"
        if name!="ai-worker":assert states[name]["started_at"]==before["services"][name]["started_at"],"Another service restarted"
    assert states["ai-worker"]["started_at"]!=before["services"]["ai-worker"]["started_at"]
    started=states["ai-worker"]["started_at"]
    started_at=datetime.fromisoformat(started.replace("Z","+00:00"))
    loaded=[]
    for _ in range(60):
        lines=subprocess.check_output(["docker","logs","--since",started,f"{PROJECT}-ai-worker-1"],stderr=subprocess.STDOUT,text=True,encoding="utf-8").splitlines()
        loaded=[]
        for line in lines:
            try:item=json.loads(line)
            except json.JSONDecodeError:continue
            if item.get("event")=="model_loaded":loaded.append(item)
        if loaded:break
        time.sleep(.5)
    assert loaded and all(item["sha256"]==expected and item["coord_attention_layers"]==2 for item in loaded),"No matching process load receipt"
    expected_names={str(c["id"]):c["name"] for c in read(ROOT/"config/ai.yaml")["classes"]}
    assert all(item["class_names"]==expected_names for item in loaded),"Loaded names differ from configured IDs"
    assert hashlib.sha256((ROOT/"models/yolov10n.pt").read_bytes()).hexdigest()==expected
    assert docker("exec",f"{PROJECT}-ai-worker-1","sha256sum","/workspace/models/yolov10n.pt").split()[0]==expected
    for relative in ("runtime.py","detection/detector.py","detection/coord_attention.py","detection/model_loader.py"):
        host=hashlib.sha256((ROOT/"ai-worker/app"/relative).read_bytes()).hexdigest()
        assert docker("exec",f"{PROJECT}-ai-worker-1","sha256sum","/workspace/ai-worker/app/"+relative).split()[0]==host
    image_read_retries=0
    def fresh_frame(camera):
        nonlocal image_read_retries
        for _ in range(150):
            frame=metadata(camera)
            if frame and datetime.fromisoformat(frame["captured_at"].replace("Z","+00:00"))>=started_at:
                try:
                    status,jpeg=authorized(f"/api/v1/cameras/{camera['public_id']}/live-frame/image?frame_sequence={frame['frame_sequence']}")
                except IncompleteRead:
                    image_read_retries+=1;time.sleep(.2);continue
                if status==200 and jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9"):return frame
            time.sleep(.2)
        raise RuntimeError("Fresh authenticated JPEG missing")
    first={c["public_id"]:fresh_frame(c) for c in enabled};time.sleep(3)
    last={c["public_id"]:fresh_frame(c) for c in enabled}
    watch=[];deadline=time.monotonic()+args.watch_seconds
    progress=folder/("watch-"+datetime.now(UTC).strftime("%Y%m%d%H%M%S")+".json")
    previous=last
    previous_at=time.monotonic()
    while time.monotonic()<deadline:
        # Always observe a complete interval. A fractional final sleep can be
        # shorter than one source frame and is not evidence of a stalled camera.
        time.sleep(5)
        # Monitor worker progress using atomic Redis metadata; validate JPEGs at
        # the boundaries rather than repeatedly race replacement of latest.jpg.
        current={c["public_id"]:metadata(c) or fresh_frame(c) for c in enabled}
        stalled=[key for key,frame in current.items() if frame["camera_session_id"]==previous[key]["camera_session_id"] and frame["frame_sequence"]<=previous[key]["frame_sequence"]]
        if stalled:
            write(progress,{"state":"failed","samples":watch,"interval_seconds":time.monotonic()-previous_at,"stalled_cameras":stalled,"previous":previous,"current":current})
            raise RuntimeError("Camera stopped progressing during a full observation interval")
        watch.append({key:{"sequence":frame["frame_sequence"],"session":frame["camera_session_id"]} for key,frame in current.items()})
        previous=current
        previous_at=time.monotonic()
        write(progress,{"state":"running","samples":watch})
    if args.watch_seconds:
        final_logs=subprocess.check_output(["docker","logs","--since",started,f"{PROJECT}-ai-worker-1"],stderr=subprocess.STDOUT,text=True,encoding="utf-8")
        assert not any(" failed (" in line or "AI worker stopped (" in line for line in final_logs.splitlines()),"Camera worker failure during final watch"
        for camera in enabled:fresh_frame(camera)
        write(progress,{"state":"passed","seconds":args.watch_seconds,"samples":watch})
    rows=[]
    for camera in enabled:
        key=camera["public_id"];a,b=first[key],last[key]
        assert a["camera_session_id"]!=b["camera_session_id"] or b["frame_sequence"]>a["frame_sequence"]
        old=before["frames"][key]
        assert old is None or b["camera_session_id"]!=old["camera_session_id"]
        for obj in b["objects"]:assert obj["canonical_track_id"].startswith(b["camera_session_id"]+":")
        rows.append({"camera_id":key,"name":camera["name"],"camera_session_id":b["camera_session_id"],"first_sequence":a["frame_sequence"],
                     "last_sequence":b["frame_sequence"],"session_changed_between_samples":a["camera_session_id"]!=b["camera_session_id"],"objects":len(b["objects"])})
    report={"checked_at":datetime.now(UTC).isoformat(),"passed":True,"model_sha256":expected,"process_started_at":started,
            "process_load_receipts":loaded,"only_AI_restarted":True,"all_eight_services_healthy":True,"camera_ROI_effective_unchanged":True,
            "five_fresh_JPEGs":rows,"counts":get("/events/counts"),"no_config_handling_or_delete_write":True}
    report["watch_seconds"]=args.watch_seconds;report["watch_samples"]=watch
    report["reauthenticated_GET_count"]=refreshes
    report["transient_incomplete_JPEG_retries"]=image_read_retries
    write(folder/"live-check.json",report)
    print("PASS new model loaded by restarted AI process; five fresh JPEGs advance; camera/ROI/config and other services unchanged")


if __name__=="__main__":main()
