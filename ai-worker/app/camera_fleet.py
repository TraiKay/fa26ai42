"""Reconcile enabled cameras with independently cancellable processing sessions."""

import time
from concurrent.futures import ThreadPoolExecutor, Future, wait
from dataclasses import dataclass
from threading import Event, Lock
from typing import Callable

from app.policy_runtime import PolicyMailbox, session_fingerprint

MAX_CAMERAS = 8


@dataclass
class CameraJob:
    camera: dict
    overrides: list[dict]
    stop: Event
    future: Future
    retry_after: float = 0
    mailbox: PolicyMailbox | None = None
    session_key: tuple | None = None


class CameraFleet:
    def __init__(self, process: Callable, clock=time.monotonic):
        self.process = process
        self.clock = clock
        self.pool = ThreadPoolExecutor(max_workers=MAX_CAMERAS, thread_name_prefix="camera")
        self.jobs: dict[str, CameraJob] = {}
        self._hot_policy = False
        self._lock = Lock()

    def enable_hot_policy(self) -> None:
        self._hot_policy = True

    def reconcile(self, snapshot: dict) -> None:
        with self._lock:
            self._reconcile_locked(snapshot)

    def _reconcile_locked(self, snapshot: dict) -> None:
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
            wanted = desired.get(camera_id)
            if wanted is None:
                job.stop.set()
            elif self._hot_policy and job.mailbox is not None:
                wanted_session = session_fingerprint(wanted[0], wanted[1])
                if wanted_session != job.session_key:
                    job.stop.set()
                elif wanted != (job.camera, job.overrides):
                    job.camera, job.overrides = wanted
                    job.mailbox.put(wanted[0], wanted[1])
            elif wanted != (job.camera, job.overrides):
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
                if self._hot_policy:
                    mailbox = PolicyMailbox()
                    future = self.pool.submit(self.process, camera, overrides, stop, policy_mailbox=mailbox)
                    self.jobs[camera_id] = CameraJob(
                        camera, overrides, stop, future,
                        mailbox=mailbox, session_key=session_fingerprint(camera, overrides),
                    )
                else:
                    future = self.pool.submit(self.process, camera, overrides, stop)
                    self.jobs[camera_id] = CameraJob(camera, overrides, stop, future)

    def reset_sessions(self) -> None:
        """Stop and drain all running camera jobs while keeping the pool ready to respawn."""
        with self._lock:
            futures = [job.future for job in self.jobs.values()]
            for job in self.jobs.values():
                job.stop.set()
            if futures:
                wait(futures, timeout=15)
            self.jobs.clear()

    def close(self) -> None:
        with self._lock:
            for job in self.jobs.values():
                job.stop.set()
        self.pool.shutdown(wait=True, cancel_futures=True)
