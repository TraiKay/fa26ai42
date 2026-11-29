"""Reconcile enabled cameras with independently cancellable processing sessions."""

import time
from concurrent.futures import ThreadPoolExecutor, Future
from dataclasses import dataclass
from threading import Event
from typing import Callable


MAX_CAMERAS = 8


@dataclass
class CameraJob:
    camera: dict
    overrides: list[dict]
    stop: Event
    future: Future
    retry_after: float = 0


class CameraFleet:
    def __init__(self, process: Callable, clock=time.monotonic):
        self.process = process
        self.clock = clock
        self.pool = ThreadPoolExecutor(max_workers=MAX_CAMERAS, thread_name_prefix="camera")
        self.jobs: dict[str, CameraJob] = {}

    def reconcile(self, snapshot: dict) -> None:
        desired = {}
        for camera in snapshot["cameras"][:MAX_CAMERAS]:
            camera_id = camera["public_id"]
            roi_ids = {roi["public_id"] for roi in camera["rois"]}
            overrides = [item for item in snapshot["overrides"]
                         if item["scope"] == "global"
                         or (item["scope"] == "camera" and item["scope_public_id"] == camera_id)
                         or (item["scope"] == "roi" and item["scope_public_id"] in roi_ids)]
            desired[camera_id] = (camera, overrides)

        for camera_id, job in list(self.jobs.items()):
            if desired.get(camera_id) != (job.camera, job.overrides):
                job.stop.set()
            if not job.future.done():
                continue
            if job.stop.is_set():
                del self.jobs[camera_id]
            elif job.future.exception() is not None:
                if not job.retry_after:
                    print(f"Camera {camera_id} failed ({type(job.future.exception()).__name__}). Retrying.", flush=True)
                    job.retry_after = self.clock() + 5
                elif self.clock() >= job.retry_after:
                    del self.jobs[camera_id]
            # A completed MP4 stays idle until disabled or reconfigured.

        for camera_id, (camera, overrides) in desired.items():
            if camera_id not in self.jobs:
                stop = Event()
                future = self.pool.submit(self.process, camera, overrides, stop)
                self.jobs[camera_id] = CameraJob(camera, overrides, stop, future)

    def close(self) -> None:
        for job in self.jobs.values():
            job.stop.set()
        self.pool.shutdown(wait=True, cancel_futures=True)
