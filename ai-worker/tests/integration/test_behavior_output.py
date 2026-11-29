from datetime import UTC, datetime, timedelta
import json
from types import SimpleNamespace
from uuid import uuid4

import cv2
import numpy as np

from app.events import behavior_output
from app.events.long_presence import LongPresence, PresenceSettings
from app.tracking.track_state_manager import TrackSnapshot


def test_behavior_stream_media_bound_and_live_frame_identity(tmp_path, monkeypatch):
    sent, published, clips = [], [], []
    redis = SimpleNamespace(xadd=lambda stream, fields: sent.append((stream,json.loads(fields["payload"]))),
                            set=lambda key, data, ex: published.append((key,json.loads(data),ex)))
    before = datetime(2026, 11, 28, tzinfo=UTC)
    camera, session = uuid4(), uuid4()
    class Clip:
        def __init__(self, path, filename, dimensions, fps):
            self.destination = path / filename
            self.count = 0
            assert fps == 4 and dimensions == (32,32)

        def write(self, frame):
            self.count += 1
            assert frame.shape == (32,32,3)

        def close(self):
            clips.append(self.count)
            self.destination.write_bytes(b"mp4")

    monkeypatch.setattr(behavior_output,"BrowserClipWriter",Clip)
    config = {"levels_by_kind":{"long_presence":"HIGH"},"history_update_seconds":5,
              "evidence":{"pre_trigger_seconds":5,"post_trigger_seconds":10,"max_clip_seconds":15}}
    output = behavior_output.BehaviorOutput(redis,tmp_path,"worker-events","live",camera,session,config,"a"*64)
    rule = LongPresence(PresenceSettings(True,("person",),6,1,2))
    people = (TrackSnapshot(1,(1,1,10,10),.9,3,"person","people",(5,10),{},frozenset({1})),)
    pixels = np.zeros((32,32,3),np.uint8)
    original = tmp_path / "original.jpg"
    assert cv2.imwrite(str(original),pixels)
    for i in range(4*30+1):
        at = i/4
        output.begin_frame(pixels, at, before+timedelta(seconds=at))
        output.accept("long_presence",rule.observe(at,people))
        if at==6:
            output.publish_live(SimpleNamespace(image_path=original,metadata={"frame_sequence":65}))
    output.accept("long_presence",SimpleNamespace(ended=rule.finish(),started=(),visible=()),end_reason="source_ended")
    rows = [item for stream,item in sent if stream=="worker-events:behavior-transition"]
    assert rows[0]["lifecycle"]=="start" and rows[-1]["lifecycle"]=="end"
    assert [item["sequence"] for item in rows]==list(range(1,len(rows)+1))
    assert rows[0]["observed_duration_ms"]==6000 and rows[-1]["observed_duration_ms"]==30000
    assert rows[-1]["end_reason"]=="source_ended" and rows[-1]["media"]["clip_path"]
    assert clips==[60] and not output.active
    key,meta,ttl=published[0]
    assert key==f"live-v2:{camera}" and ttl==30
    assert meta["schema_version"]=="2.0.0" and meta["behaviors"][0]["observed_duration_ms"]==6000
    assert meta["behaviors"][0]["person_track_ids"]==[f"{session}:1"]
    assert f"{session}:65".encode() in (tmp_path/meta["image_path"]).read_bytes()
    assert cv2.imread(str(tmp_path/meta["image_path"])).shape == (32,32,3)
