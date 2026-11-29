"""Run the real v2 engine against the isolated browser-test API, never an app DB."""
import json
import os
import time
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

from app.config.events_config import load_events_config
from app.events.security_event_engine import EventFrame, EventObservation, SecurityEventEngine
from app.runtime_config import camera_configuration
from app.zones.zone_manager import Zone


def main():
    base=os.environ["POLICY_TEST_API"]
    if base not in ("http://127.0.0.1:18000","http://127.0.0.1:18004"):
        raise ValueError("Only isolated browser-test API ports are allowed")
    run_id=os.environ["E2E_RUN_ID"]
    def request(path,data=None,token=None):
        headers={"Content-Type":"application/json","X-E2E-Run":run_id}
        if token:headers["Authorization"]="Bearer "+token
        body=json.dumps(data).encode() if data is not None else None
        with urlopen(Request(base+path,data=body,headers=headers),timeout=15) as response:return json.load(response)
    token=request("/api/v1/auth/token",{"username":"e2e-admin","password":"e2e-"+run_id})["access_token"]
    effective=request("/api/v1/config-revisions/effective?scope=global",token=token)
    cameras=request("/api/v1/cameras",token=token);camera=next(row for row in cameras if row["name"]=="Camera E2E")
    roi=request(f"/api/v1/cameras/{camera['public_id']}/rois",token=token)[0]
    root=Path(__file__).resolve().parents[2]
    ai=json.loads((root/"config/ai.yaml").read_text("utf8"));events=json.loads((root/"config/events.yaml").read_text("utf8"))
    _,events=camera_configuration(ai,events,camera["public_id"],[{"scope":"global","scope_public_id":None,"config":effective["active_override"]}])
    directory=root/"ai-worker/.runtime/task04-policy-smoke"/run_id/str(uuid4())
    directory.mkdir(parents=True,exist_ok=True)
    path=directory/"effective-events.json";path.write_text(json.dumps(events),"utf8");config=load_events_config(path)
    zone=Zone(zone_id=roi["public_id"],name=roi["name"],rule_type="intrusion",polygon=((0,0),(160,0),(160,96),(0,96)),groups_watched=frozenset({"people"}))
    track=str(uuid4())+":8"
    item=EventObservation(zone,track,3,"person","people",.95,(16,20,51,70),(33,70),"person")
    engine=SecurityEventEngine(config);now=time.time();start=now-max(60,config.timing.update_interval_seconds)-config.timing.debounce_seconds
    transitions=engine.process_frame(EventFrame(camera["public_id"],start,(item,)))
    if not transitions:
        transitions=engine.process_frame(EventFrame(camera["public_id"],start+config.timing.debounce_seconds,(item,)))
    initial=transitions[0].payload
    request("/_e2e/policy-event",initial)
    updated=engine.process_frame(EventFrame(camera["public_id"],now,(item,)))[0].payload
    request("/_e2e/policy-event",updated)
    saved=request(f"/api/v1/events/{initial['event_id']}",token=token)
    assert saved["risk_level"]==initial["risk"]["level"]==updated["risk"]["level"]
    assert saved["risk_score"]==initial["risk"]["score"]==updated["risk"]["score"]
    assert saved["metadata"]["attributes"]["risk_policy"]==initial["attributes"]["risk_policy"]
    print(json.dumps({"event_id":initial["event_id"],"canonical_track_id":track,"level":saved["risk_level"],"score":saved["risk_score"],"revision":effective["current_revision"],"real_engine":True,"left_active_for_freshness_test":True}))


if __name__=="__main__":main()
