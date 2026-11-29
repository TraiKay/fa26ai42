"""Read-only D5 API check. Only clone mode sends a rejected missing-precondition DELETE."""
from __future__ import annotations
import argparse
from datetime import UTC,datetime
import hashlib
import json
from pathlib import Path
import time
from urllib.error import HTTPError,URLError
from urllib.request import Request,urlopen


def check(folder,clone=False,paused=False,frames=False):
    manifest=json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    env=dict(line.split("=",1) for line in (folder/"source-private.env").read_text(encoding="utf-8").splitlines() if line)
    base="http://127.0.0.1:"+("18008" if clone else "18082")
    def fetch(path,token=None,method=None,data=None,headers=None):
        values={**(headers or {}),**({"Authorization":"Bearer "+token} if token else {})}
        if data is not None:values["Content-Type"]="application/json"
        request=Request(base+path,headers=values,data=json.dumps(data).encode() if data is not None else None,method=method)
        try:
            with urlopen(request,timeout=15) as response:return response.status,response.read(),dict(response.headers)
        except HTTPError as error:return error.code,error.read(),dict(error.headers)
    for _ in range(40):
        try:
            if fetch("/health")[0]==200:break
        except URLError:pass
        time.sleep(.5)
    else:raise RuntimeError("API not healthy")
    assert fetch("/api/v1/events/groups")[0]==401
    status,body,_=fetch("/api/v1/auth/token",data={"username":env["BOOTSTRAP_ADMIN_USERNAME"],"password":env["BOOTSTRAP_ADMIN_PASSWORD"]})
    assert status==200;token=json.loads(body)["access_token"]
    def get(path):
        status,body,_=fetch("/api/v1"+path,token);assert status==200,(path,status);return json.loads(body)
    assert get("/auth/me")["role"]=="admin"
    cameras=get("/cameras");enabled=[camera for camera in cameras if camera["enabled"]]
    allgroups=get("/events/groups?chip=all&limit=50");counts=get("/events/counts")
    assert allgroups["items"]
    detail=get("/events/groups/"+allgroups["items"][0]["group_id"])
    assert get("/events/groups/"+detail["group_id"]+"/events?limit=50")["items"]
    closed=get("/events/groups?chip=closed&limit=50")
    assert all(group["pending_count"]==0 for group in closed["items"])
    report={"checked_at":datetime.now(UTC).isoformat(),"project":manifest["project"],"clone":clone,"existing_admin_login":True,
            "unauthenticated_401":True,"group_list_counts_detail_occurrences":True,"cameras":len(cameras),"enabled_cameras":len(enabled),
            "closed_group_ids":[g["group_id"] for g in closed["items"]],"levels":get("/config-revisions/effective?scope=global")["effective_config"]["risk"]["levels_by_event_type"],
            "counts":counts,"no_handling_config_or_delete_write":True}
    if clone:
        status,_,_=fetch("/api/v1/events/groups/"+detail["group_id"],token,method="DELETE")
        assert status==428;report["missing_If_Match_rejected_428_without_mutation"]=True
    else:
        for path in ("/","/events","/live"):
            assert hashlib.sha256(fetch(path)[1]).hexdigest()==manifest["bundle_sha256"]
        report["HTTP_bundle_matches_locked_candidate"]=True
    if frames:
        def frame(camera):
            for _ in range(100):
                status,body,_=fetch(f"/api/v1/cameras/{camera['public_id']}/live-frame",token)
                if status==200:
                    metadata=json.loads(body)
                    status,jpeg,_=fetch(f"/api/v1/cameras/{camera['public_id']}/live-frame/image?frame_sequence={metadata['frame_sequence']}",token)
                    if status==200 and jpeg.startswith(b"\xff\xd8"):return metadata
                time.sleep(.2)
            raise RuntimeError("Live metadata/JPEG not ready")
        first={c["public_id"]:frame(c) for c in enabled};time.sleep(3)
        last={c["public_id"]:frame(c) for c in enabled}
        report["live"]=[{"camera_id":c["public_id"],"name":c["name"],"first_sequence":first[c["public_id"]]["frame_sequence"],"last_sequence":last[c["public_id"]]["frame_sequence"],
                         "session_changed":first[c["public_id"]]["camera_session_id"]!=last[c["public_id"]]["camera_session_id"]} for c in enabled]
        assert all(row["session_changed"] or row["last_sequence"]>row["first_sequence"] for row in report["live"])
    name="rehearsal-api.json" if clone else "paused-api.json" if paused else "live-api.json"
    (folder/name).write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("PASS D5 API",name,"cameras",len(cameras),"enabled",len(enabled),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clone",action="store_true");parser.add_argument("--paused",action="store_true");parser.add_argument("--frames",action="store_true");parser.add_argument("--folder",type=Path)
    args=parser.parse_args()
    if args.clone and (not args.folder or str(args.folder)!="/release"):raise SystemExit("Clone check runs inside candidate container only")
    if args.folder is None:
        from group_delete_release import folder_current
        args.folder=folder_current()
    check(args.folder,args.clone,args.paused,args.frames)
