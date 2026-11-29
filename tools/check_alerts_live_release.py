"""Authenticated, read-only smoke for the approved 18082 release (login POST only)."""
import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from prepare_alerts_rollout import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames",action="store_true")
    frames = parser.parse_args().frames
    folder = Path((ROOT/"infra/.runtime/alerts-cutover/current.txt").read_text().strip())
    release = json.loads((folder/"approved-release.json").read_text())
    frontend_manifest = ROOT/"infra/.runtime/frontend-release-current.json"
    frontend_release = json.loads(frontend_manifest.read_text(encoding="utf-8-sig")) if frontend_manifest.is_file() else release
    assert frontend_release.get("project", release["project"]) == release["project"]
    assert (folder/"source-schema-report.json").exists()
    env = dict(line.split("=",1) for line in (folder/"source-schema-private.env").read_text().splitlines())
    base = "http://127.0.0.1:18082"
    def fetch(path,token=None,headers=None,data=None):
        headers = {**(headers or {}),**({"Authorization":f"Bearer {token}"} if token else {})}
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = Request(base+path,headers=headers,data=json.dumps(data).encode() if data is not None else None)
        with urlopen(request,timeout=15) as response:
            return response.status,response.read(),dict(response.headers)
    for path in ("/","/live","/events"):
        assert hashlib.sha256(fetch(path)[1]).hexdigest() == frontend_release["frontend_index_sha256"]
    token = json.loads(fetch("/api/v1/auth/token",data={"username":env["BOOTSTRAP_ADMIN_USERNAME"],"password":env["BOOTSTRAP_ADMIN_PASSWORD"]})[1])["access_token"]
    def get(path):
        return json.loads(fetch("/api/v1"+path,token)[1])
    actor = get("/auth/me")
    assert actor["role"] == "admin"
    cameras = get("/cameras")
    enabled = [camera for camera in cameras if camera["enabled"]]
    assert len(cameras) == 13 and len(enabled) == 5
    rois = [roi for camera in cameras for roi in get(f"/cameras/{camera['public_id']}/rois")]
    assert len(rois) == 1
    groups = get("/events/groups?chip=all&limit=50")
    counts = get("/events/counts")
    assert groups["items"]
    detail = get("/events/groups/"+groups["items"][0]["group_id"])
    occurrences = get("/events/groups/"+detail["group_id"]+"/events?limit=50")
    assert occurrences["items"]
    effective = get("/config-revisions/effective?scope=global")
    assert set(effective["effective_config"]["risk"]["levels_by_event_type"].values()) == {"HIGH"}
    snapshots = 0
    for event in get("/events?limit=20"):
        if event["snapshot_path"]:
            try:
                status,content,_ = fetch(f"/api/v1/events/{event['event_id']}/snapshot",token)
                if status == 200 and content.startswith(b"\xff\xd8"):
                    snapshots += 1
                    break
            except HTTPError as error:
                if error.code != 404:
                    raise
    assert snapshots, "No readable existing JPEG found"
    report = {"checked_at":datetime.now(UTC).isoformat(),"bundle_hash_matches":True,"existing_login_passed":True,
              "cameras":len(cameras),"enabled_cameras":len(enabled),"rois":len(rois),"group_page_rows":len(groups["items"]),
              "pending_events":counts["pending"]["event_count"],"effective_levels":effective["effective_config"]["risk"]["levels_by_event_type"],
              "existing_snapshot_JPEG_passed":True,"no_handling_or_config_write":True}
    if frames:
        def read_frame(camera):
            for _ in range(120):
                status,data,_ = fetch(f"/api/v1/cameras/{camera['public_id']}/live-frame",token)
                if status == 204:
                    time.sleep(.25)
                    continue
                metadata = json.loads(data)
                try:
                    _,jpeg,_ = fetch(f"/api/v1/cameras/{camera['public_id']}/live-frame/image?frame_sequence={metadata['frame_sequence']}",token)
                    assert jpeg.startswith(b"\xff\xd8")
                    return metadata
                except HTTPError as error:
                    if error.code not in (404,409):
                        raise
            raise RuntimeError("Live JPEG not ready")
        first = {camera["public_id"]:read_frame(camera) for camera in enabled}
        time.sleep(3)
        last = {camera["public_id"]:read_frame(camera) for camera in enabled}
        report["live"] = [{"camera_id":camera["public_id"],"name":camera["name"],
                           "first_sequence":first[camera["public_id"]]["frame_sequence"],"last_sequence":last[camera["public_id"]]["frame_sequence"],
                           "session_changed":first[camera["public_id"]]["camera_session_id"] != last[camera["public_id"]]["camera_session_id"]} for camera in enabled]
        assert all(item["session_changed"] or item["last_sequence"]>item["first_sequence"] for item in report["live"])
    target = folder/("live-api-check.json" if frames else "paused-api-check.json")
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
