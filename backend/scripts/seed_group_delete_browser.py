"""Create isolated synthetic groups in an already-created browser test schema only."""
from __future__ import annotations

from copy import deepcopy
from datetime import UTC,datetime,timedelta
import json
import os
from pathlib import Path
import re
from uuid import UUID,uuid4

from sqlalchemy import create_engine,select,text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from fa26ai42_backend.event_ingestion import EventIngestionService,default_event_schema_path
from fa26ai42_backend.models import Camera,Event,EventGroup,Roi


def main():
    run_id=os.environ["E2E_RUN_ID"]
    url=make_url(os.environ["TEST_DATABASE_URL"])
    if (not re.fullmatch(r"[a-f0-9]{32}",run_id) or url.drivername!="postgresql+psycopg"
            or (url.host,url.port,url.database,url.username)!=("127.0.0.1",55432,"fa26ai42_migration_test","fa26ai42_test") or url.query):
        raise ValueError("Only the fixed local test DB and browser_<run_id> schema are allowed")
    schema="browser_"+run_id
    root=Path(__file__).resolve().parents[2]
    template=json.loads((root/"docs/contracts/examples/event-start-v1.json").read_text(encoding="utf-8"))
    engine=create_engine(url,connect_args={"options":f"-csearch_path={schema}"})
    ingester=EventIngestionService(default_event_schema_path())
    groups=[]
    try:
        with Session(engine) as session,session.begin():
            assert session.scalar(text("SELECT current_schema()"))==schema
            camera=Camera(name="Camera thử xóa nhóm",source_type="file",source_uri="samples/delete-fixture.mp4",enabled=False)
            session.add(camera);session.flush()
            roi=Roi(camera_id=camera.id,name="Vùng thử xóa",rule_type="intrusion",polygon=[[0,0],[1,0],[1,1]],
                    coordinate_space={"width":1,"height":1,"mode":"normalized"},groups_watched=["people"],groups_forbidden=[],rule_parameters={},enabled=False)
            session.add(roi);session.flush()
            base=datetime.now(UTC)-timedelta(hours=4)
            for index,(name,count) in enumerate((("primary",2),("uncertain",1),("pending",1))):
                ids=[]
                for member in range(count):
                    payload=deepcopy(template);event_id=str(uuid4());track=f"{uuid4()}:8"
                    payload.update(event_id=event_id,camera_id=str(camera.public_id),roi_id=str(roi.public_id),canonical_track_id=track,
                                   dedup_key=f"{camera.public_id}:{roi.public_id}:intrusion:{track}")
                    at=base+timedelta(hours=index,seconds=member*2)
                    payload["timestamps"]={"started_at":at.isoformat(),"last_observed_at":at.isoformat(),"ended_at":None}
                    payload["media"]={"snapshot_path":None,"clip_path":None}
                    ingester.ingest(session,payload);ids.append(event_id)
                    if name!="pending":
                        end=deepcopy(payload);end["lifecycle"]="end";end_at=(at+timedelta(seconds=1)).isoformat()
                        end["timestamps"].update(last_observed_at=end_at,ended_at=end_at);ingester.ingest(session,end)
                event=session.scalar(select(Event).where(Event.event_id==UUID(ids[0])))
                group=session.get(EventGroup,event.group_id)
                groups.append({"name":name,"group_id":str(group.public_id),"event_ids":ids})
            result={"camera_id":str(camera.public_id),"roi_id":str(roi.public_id),"groups":groups,"synthetic":True}
    finally:
        engine.dispose()
    print(json.dumps(result))


if __name__=="__main__":
    main()
