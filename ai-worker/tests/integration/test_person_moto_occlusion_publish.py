"""A confirmed semantic track must retain its canonical base during partial occlusion."""
from datetime import datetime,UTC
from types import SimpleNamespace
from uuid import uuid4

import numpy as np

from app.events.pipeline_adapter import event_frame_from_pipeline
from app.live.live_frame_publisher import LiveFramePublisher,LiveFramePublisherConfig
from app.pipeline import PipelineFrameResult,EntityROIMatch
from app.zones.zone_manager import Zone,ZoneManager
from tests.unit.test_track_state_manager import create_manager,observation


def test_hidden_motorbike_keeps_same_semantic_ID_and_publishable_base_until_release(tmp_path):
    manager=create_manager(association_enabled=True)
    person=observation(30,3,(5.,0.,15.,20.))
    moto=observation(40,0,(0.,10.,20.,30.))
    manager.observe_frame([person,moto],frame_number=1,observed_at=1.)
    confirmed=manager.observe_frame([person,moto],frame_number=2,observed_at=2.)
    canonical=confirmed.entities[0].canonical_id
    grace=manager.observe_frame([person],frame_number=3,observed_at=3.)
    assert [item.stable_class_name for item in confirmed.observed_tracks] == ["person", "moto"]
    assert [item.stable_class_name for item in grace.observed_tracks] == ["person"]
    assert grace.entities[0].canonical_id==canonical
    assert grace.entities[0].semantic_class=="person_moto"
    roi=Zone(str(uuid4()),"test","intrusion",((0.,0.),(64.,0.),(64.,64.),(0.,64.)),groups_watched=frozenset({"two_wheelers"}))
    result=PipelineFrameResult(3,3.,1,grace,(EntityROIMatch(grace.entities[0],(roi.zone_id,)),))
    session=uuid4();camera=uuid4()
    publisher=LiveFramePublisher(SimpleNamespace(set=lambda *args:True),LiveFramePublisherConfig(tmp_path,"test",5,90),camera_id=camera,camera_session_id=session)
    published=publisher.publish(np.zeros((64,64,3),np.uint8),result,captured_at=datetime.now(UTC))
    assert published.metadata["objects"][0]["canonical_track_id"]==f"{session}:{canonical}"
    assert published.metadata["objects"][0]["class_name"]=="moto"
    event=event_frame_from_pipeline(camera_id=str(camera),camera_session_id=str(session),source_timestamp_utc=3.,pipeline_result=result,zone_manager=ZoneManager([roi]))
    assert event.observations[0].canonical_track_id==f"{session}:{canonical}"
    released=manager.observe_frame([person],frame_number=4,observed_at=4.)
    assert [entity.semantic_class for entity in released.entities]==["person"]
    assert canonical not in {track.canonical_id for track in released.tracks}
