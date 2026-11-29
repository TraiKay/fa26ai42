"""Offline fallback wiring test; simulated workers only, no GPU/model/Redis writes."""
import json
import os
from pathlib import Path
import shutil
from threading import Event, Lock
import time

from app.camera_fleet import CameraFleet
from app import runtime

seen, lock = set(), Lock()


def worker(camera, _overrides, stop):
    with lock:
        seen.add(camera["public_id"])
    stop.wait(5)


fleet = CameraFleet(worker)
try:
    cameras = [{"public_id":f"test-{index}","source_type":"file","rois":[]} for index in range(5)]
    fleet.reconcile({"cameras":cameras,"overrides":[]})
    deadline = time.monotonic()+3
    while len(seen)<5 and time.monotonic()<deadline:
        time.sleep(.01)
    assert len(seen) == 5 and len(fleet.jobs) == 5
finally:
    fleet.close()

stop, calls = Event(), []


def fake_camera(*_args):
    calls.append("eof")
    if len(calls) == 2:
        stop.set()
    return "eof"


runtime.run_camera = fake_camera
os.environ["SIMULATE_VIDEO_LOOP"] = "1"
assert runtime.process_camera(None,{"source_type":"file"},[],stop,Path("/tmp")) == "reload"
assert len(calls) == 2
assert shutil.which("ffmpeg")
config = json.loads(Path("/workspace/config/events.yaml").read_text())
assert config["schema_version"] == "1.0.0"
print(json.dumps({"five_concurrent_simulated_camera_jobs":True,"video_loop_wiring":True,"ffmpeg_present":True,
                  "config_schema":config["schema_version"],"offline":True,"real_video_GPU_recovery_not_tested":True}))
