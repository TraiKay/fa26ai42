"""Snapshot and pre/post-event clip orchestration."""

from __future__ import annotations

from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
import logging
from pathlib import Path
from uuid import uuid4

import numpy as np

from app.config.events_config import MediaConfig
from app.events.security_event_engine import EventTransition
from app.media.evidence_cropper import EvidenceCropper
from app.media.browser_clip_writer import BrowserClipWriter

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class FrameSample:
    observed_at: float
    frame: np.ndarray


@dataclass(slots=True)
class _ActiveClip:
    event_id: str
    camera_id: str
    frames: list[FrameSample] = field(default_factory=list)
    snapshot_path: str | None = None
    clip_path: str | None = None
    ended_at: float | None = None
    evidence: dict | None = None


class EvidenceManager:
    """Keep per-camera pre-roll and write event evidence under project root."""

    def __init__(
        self,
        project_root: str | Path,
        config: MediaConfig,
        *,
        source_fps: float,
        sampled_replay: bool = False,
        async_clips: bool = False,
    ) -> None:
        if source_fps <= 0:
            raise ValueError("source_fps must be positive")
        self.project_root = Path(project_root).resolve()
        self.config = config
        self.source_fps = source_fps
        self.sampled_replay = sampled_replay
        self.async_clips = async_clips
        self._clip_executor: ThreadPoolExecutor | None = (
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="evidence-clip")
            if async_clips
            else None
        )
        self._pending_clips: list[Future[None]] = []
        self.output_root = (self.project_root / Path(config.relative_root)).resolve()
        if self.project_root not in self.output_root.parents:
            raise ValueError("media relative_root must remain inside project_root")
        self._cropper = EvidenceCropper(
            self.output_root,
            padding=0,
            minimum_size=1,
            maximum_snapshots_per_event=1,
            enabled=config.snapshot_enabled,
        )
        self._buffers: dict[str, deque[FrameSample]] = {}
        self._last_frame_at: dict[str, float] = {}
        self._active: dict[str, _ActiveClip] = {}

    def observe_frame(
        self,
        camera_id: str,
        observed_at: float,
        frame: np.ndarray,
    ) -> None:
        previous = self._last_frame_at.get(camera_id)
        if previous is not None and observed_at < previous:
            raise ValueError("evidence source timestamp cannot move backwards")
        self._last_frame_at[camera_id] = observed_at
        sample = FrameSample(observed_at, frame.copy())
        buffer = self._buffers.setdefault(camera_id, deque())
        if not self.config.clip_enabled:
            buffer.clear()
            buffer.append(sample)
            return
        buffer.append(sample)
        oldest_allowed = observed_at - self.config.pre_event_seconds
        while buffer and buffer[0].observed_at < oldest_allowed:
            buffer.popleft()

        completed: list[str] = []
        for event_id, clip in self._active.items():
            if clip.camera_id != camera_id:
                continue
            clip.frames.append(sample)
            if (
                clip.ended_at is not None
                and observed_at >= clip.ended_at + self.config.post_event_seconds
            ):
                completed.append(event_id)
        for event_id in completed:
            self._submit_finalize(self._active.pop(event_id))

    def handle_transition(self, transition: EventTransition) -> EventTransition:
        payload = deepcopy(transition.payload)
        event_id = str(payload["event_id"])
        camera_id = str(payload["camera_id"])
        lifecycle = str(payload["lifecycle"])
        observed_at = float(payload["attributes"]["source_timestamp"])

        if lifecycle == "start":
            existing = self._active.get(event_id)
            if existing is not None:
                payload["media"]["snapshot_path"] = existing.snapshot_path
                if existing.evidence is not None:
                    payload["attributes"]["evidence"] = deepcopy(existing.evidence)
                return EventTransition(payload)
            buffer = self._buffers.get(camera_id)
            if not buffer:
                raise RuntimeError("event start has no observed frame for evidence")
            clip = _ActiveClip(
                event_id=event_id,
                camera_id=camera_id,
                frames=list(buffer) if self.config.clip_enabled else [],
            )
            captured = next((sample for sample in reversed(buffer) if sample.observed_at == observed_at), None)
            bbox_data = payload["object"]["bbox"]
            bbox = (
                float(bbox_data["x1"]),
                float(bbox_data["y1"]),
                float(bbox_data["x2"]),
                float(bbox_data["y2"]),
            )
            if captured is not None:
                import cv2
                try:
                    saved = self._cropper.save_snapshot(captured.frame, bbox, event_id, round(observed_at * 1000))
                    if saved is not None:
                        clip.snapshot_path = self._relative(saved)
                except (OSError, cv2.error):
                    logger.warning("Event crop could not be saved: %s", event_id)
                if self.config.full_snapshot_enabled:
                    try:
                        clip.evidence = self._save_full_snapshot(captured, bbox, event_id)
                    except (OSError, ValueError, cv2.error):
                        logger.warning("Event full snapshot could not be saved: %s", event_id)
            else:
                logger.warning("Event capture frame is no longer buffered: %s", event_id)
            self._active[event_id] = clip
            payload["media"]["snapshot_path"] = clip.snapshot_path
            if clip.evidence is not None:
                payload["attributes"]["evidence"] = deepcopy(clip.evidence)
        else:
            clip = self._active.get(event_id)
            if clip is not None:
                payload["media"]["snapshot_path"] = clip.snapshot_path
                if clip.evidence is not None:
                    payload["attributes"]["evidence"] = deepcopy(clip.evidence)
                if lifecycle == "end" and not self.config.clip_enabled:
                    del self._active[event_id]
                elif lifecycle == "end":
                    clip.ended_at = observed_at
                    clip.clip_path = (
                        Path(self.config.relative_root) / event_id / "clip.mp4"
                    ).as_posix()
                    payload["media"]["clip_path"] = clip.clip_path
                    if self.config.post_event_seconds == 0:
                        del self._active[event_id]
                        self._submit_finalize(clip)
        return EventTransition(payload)

    def _save_full_snapshot(self, sample: FrameSample, bbox: tuple, event_id: str) -> dict:
        import cv2
        height, width = sample.frame.shape[:2]
        x1, y1, x2, y2 = bbox
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError("Capture bbox must fit source frame")
        target = (self.output_root / event_id / "full.jpg").resolve()
        if not target.is_relative_to(self.output_root) or target.exists():
            raise ValueError("Capture path is unsafe or already exists")
        ok, encoded = cv2.imencode(".jpg", sample.frame)
        if not ok:
            raise OSError("Full snapshot encoding failed")
        target.parent.mkdir(parents=True, exist_ok=True)
        pending = target.with_name(f"full-{uuid4().hex}.part")
        pending.write_bytes(encoded.tobytes())
        pending.replace(target)
        return {"version": "1.0.0", "full_snapshot_path": self._relative(target),
                "bbox_at_capture": {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
                "source_width": width, "source_height": height,
                "captured_at": datetime.fromtimestamp(sample.observed_at, UTC).isoformat(timespec="milliseconds")}

    def _relative(self, path: str | Path) -> str:
        return Path(path).resolve().relative_to(self.project_root).as_posix()

    def _finalize(self, clip: _ActiveClip) -> None:
        # Callers finalize only a started clip with frames and an assigned end path.
        first_frame = clip.frames[0].frame
        height, width = first_frame.shape[:2]
        writer = None
        try:
            fps = self.source_fps
            if self.sampled_replay:
                # Give the sampled clip the original elapsed duration using its average cadence.
                elapsed = clip.frames[-1].observed_at - clip.frames[0].observed_at
                fps = min(fps, len(clip.frames) / (elapsed + 1 / fps))
            writer = BrowserClipWriter(self.project_root, clip.clip_path, (width, height), fps)
            for sample in clip.frames:
                writer.write(sample.frame)
        except (OSError, ValueError):
            if writer is not None:
                try:
                    writer.close(publish=False)
                except OSError:
                    pass
            logger.warning("Event clip could not be encoded: %s", clip.event_id)
            return
        try:
            writer.close()
        except OSError:
            logger.warning("Event clip could not be finalized: %s", clip.event_id)

    def _submit_finalize(self, clip: _ActiveClip) -> None:
        if not self.async_clips:
            self._finalize(clip)
            return
        self._pending_clips = [future for future in self._pending_clips if not future.done()]
        if self._clip_executor is None:
            self._clip_executor = ThreadPoolExecutor(
                max_workers=1,
                thread_name_prefix="evidence-clip",
            )
        self._pending_clips.append(self._clip_executor.submit(self._finalize, clip))

    def _wait_pending_clips(self, *, shutdown: bool = False) -> None:
        pending, self._pending_clips = self._pending_clips, []
        for future in pending:
            try:
                future.result()
            except Exception:
                logger.exception("Unexpected failure in background clip finalizer")
        if shutdown and self._clip_executor is not None:
            self._clip_executor.shutdown(wait=True)
            self._clip_executor = None

    def flush(self) -> None:
        for clip in list(self._active.values()):
            if clip.clip_path is not None:
                self._submit_finalize(clip)
        self._active.clear()
        self._wait_pending_clips(shutdown=True)

    def reset(self) -> None:
        self._wait_pending_clips(shutdown=True)
        self._buffers.clear()
        self._last_frame_at.clear()
        self._active.clear()
        self._cropper.reset()
