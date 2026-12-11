"""Exercise the deployment supervisor and, on request, eight real YOLO pipelines."""

import json
import os
from concurrent.futures import wait
from pathlib import Path
from threading import Barrier, Lock
from uuid import uuid4

import cv2
import numpy as np
import pytest

from app.camera_fleet import CameraFleet
from app.runtime import run_camera


def test_reconcile_reloads_only_affected_camera_and_contains_failures():
    cameras = [{"public_id": str(i), "rois": [{"public_id": f"roi-{i}"}]} for i in range(9)]
    snapshot = {"cameras": cameras, "overrides": []}
    clock = [10]
    def process(camera, overrides, stop):
        if camera == cameras[2]:
            raise ValueError("bad source")
        if camera == cameras[0]:
            stop.wait(10)
        return "eof"

    fleet = CameraFleet(process, lambda: clock[0])
    try:
        fleet.reconcile(snapshot)
        jobs = fleet.jobs.copy()
        assert list(jobs) == [str(i) for i in range(8)]
        wait([job.future for key, job in jobs.items() if key != "0"])
        snapshot["overrides"] = [{"scope": "roi", "scope_public_id": "roi-0", "config": {}}]
        fleet.reconcile(snapshot)
        jobs["0"].future.result(timeout=5)
        assert jobs["0"].stop.is_set() and not jobs["1"].stop.is_set()
        fleet.reconcile(snapshot)
        assert jobs["0"] is not fleet.jobs["0"]
        assert jobs["1"] is fleet.jobs["1"] and jobs["2"] is fleet.jobs["2"]
        clock[0] += 6
        snapshot["cameras"] = cameras[1:]
        fleet.reconcile(snapshot)
        assert jobs["2"] is not fleet.jobs["2"] and "8" in fleet.jobs
    finally:
        fleet.close()


@pytest.mark.skipif(os.environ.get("RUN_MULTI_CAMERA_MODEL") != "1", reason="opt-in local model smoke")
def test_eight_concurrent_mp4_sessions_with_owner_weights(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[3]
    config = tmp_path / "config"
    config.mkdir()
    ai = json.loads((root / "config/ai.yaml").read_text(encoding="utf-8"))
    ai["model_chain"][0]["path"] = str(root / ai["model_chain"][0]["path"])
    (config / "ai.yaml").write_text(json.dumps(ai), encoding="utf-8")
    (config / "events.yaml").write_bytes((root / "config/events.yaml").read_bytes())
    for key, value in {"MEDIA_ROOT": str(tmp_path / "media"), "VIDEO_ROOT": str(tmp_path)}.items():
        monkeypatch.setenv(key, value)

    cameras = []
    for number in range(8):
        name = f"camera-{number}.mp4"
        writer = cv2.VideoWriter(str(tmp_path / name), cv2.VideoWriter_fourcc(*"mp4v"), 4, (160, 96))
        assert writer.isOpened()
        for index in range(8):
            writer.write(np.full((96, 160, 3), (number * 29, index * 10, 64), np.uint8))
        writer.release()
        cameras.append({"public_id": str(uuid4()), "source_type": "file", "source_uri": name,
                        "secret_ref": None, "rois": []})

    class FrameSink:
        def __init__(self):
            self.frames = {}
            self.lock = Lock()

        def set(self, key, value):
            with self.lock:
                self.frames.setdefault(key, []).append(json.loads(value))

    sink = FrameSink()
    # All eight processing sessions must enter before any source can finish.
    start = Barrier(8, timeout=30)
    def process(camera, overrides, stop):
        start.wait()
        return run_camera(sink, camera, overrides, stop, tmp_path)

    fleet = CameraFleet(process)
    try:
        fleet.reconcile({"cameras": cameras, "overrides": []})
        results = [job.future.result(timeout=120) for job in fleet.jobs.values()]
        assert results == ["eof"] * 8
    finally:
        fleet.close()
    sessions = set()
    for number, camera in enumerate(cameras):
        frames = sink.frames["live-frame-v1:" + camera["public_id"]]
        assert frames and all(frame["camera_id"] == camera["public_id"] for frame in frames)
        sessions.add(frames[-1]["camera_session_id"])
        jpeg = cv2.imread(str(tmp_path / "media/live" / camera["public_id"] / "latest.jpg"))
        assert jpeg.shape[:2] == (96, 160)
        assert abs(float(jpeg[30, 30, 0]) - number * 29) <= 8
    assert len(sessions) == 8
