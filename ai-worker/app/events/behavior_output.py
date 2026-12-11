"""Publish behavior transitions, bounded media and frame-matched Live v2 metadata."""

from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
import json
import logging
from math import floor
from pathlib import Path

import cv2
import numpy as np

from app.media.browser_clip_writer import BrowserClipWriter

logger = logging.getLogger(__name__)
EVIDENCE_FPS = 4
MAX_PENDING_CLIPS = 16
LIVE_SLOTS = 64


def atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".part")
    pending.write_bytes(content)
    pending.replace(path)


def jpeg(frame) -> bytes:
    ok, data = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        raise OSError("JPEG encoding failed")
    return data.tobytes()


@dataclass(slots=True)
class _Occurrence:
    kind: str
    item: object
    last_sent: float
    config_checksum: str
    risk_level: str
    sequence: int = 0
    snapshot_path: str | None = None
    clip_path: str | None = None
    samples: list[tuple[float, bytes]] = field(default_factory=list)
    clip_pending: bool = False


class BehaviorOutput:
    def __init__(
        self,
        redis,
        media: Path,
        stream: str,
        live_prefix: str,
        camera_id,
        session_id,
        config,
        checksum,
        live_ttl_seconds: int = 30,
    ):
        if live_ttl_seconds <= 0:
            raise ValueError("live_ttl_seconds must be positive")
        self.redis, self.media = redis, media
        self.stream, self.live_prefix = f"{stream}:behavior-transition", f"{live_prefix}-v2"
        self.camera_id, self.session_id = str(camera_id), str(session_id)
        self.config, self.checksum = config, checksum
        self.live_ttl_seconds = live_ttl_seconds
        self.evidence = config["evidence"]
        self.active: dict[str, _Occurrence] = {}
        self.buffer: deque[tuple[float, bytes]] = deque(maxlen=EVIDENCE_FPS*15+1)
        self.offset: float | None = None
        self.last_sample: float | None = None
        self.at: float | None = None
        self.frame = None
        self.visible: list[dict] = []

    def update_policy(self, config: dict, checksum: str) -> None:
        """Update checksum/config for future occurrences without mutating active ones."""
        self.config = config
        self.checksum = checksum

    def begin_frame(self, frame, at, captured_at):
        self.visible = []
        self.at, self.frame = at, frame
        if self.offset is None:
            self.offset = captured_at.timestamp() - at
        if self.last_sample is not None and at - self.last_sample < 1 / EVIDENCE_FPS - 1e-9:
            return
        self.last_sample = at
        try:
            height, width = frame.shape[:2]
            scale = min(1, 640 / max(width, height))
            small = cv2.resize(frame, (max(2, round(width*scale)), max(2, round(height*scale)))) if scale < 1 else frame
            sample = (at, jpeg(small))
        except (OSError, cv2.error):
            logger.warning("Behavior evidence sample could not be encoded")
            return
        self.buffer.append(sample)
        pre = float(self.evidence["pre_trigger_seconds"])
        while self.buffer and self.buffer[0][0] < at - pre:
            self.buffer.popleft()
        for entry in self.active.values():
            if entry.clip_pending and at <= entry.item.started_at + self.evidence["post_trigger_seconds"]:
                entry.samples.append(sample)

    def _subjects(self, kind, item):
        track = lambda identifier: f"{self.session_id}:{identifier}"
        if kind == "long_presence":
            person = track(item.track_id)
            return None, [person], None, None, person
        people = [track(identifier) for identifier in item.person_track_ids]
        if kind == "person_near_moto":
            moto = track(item.vehicle_track_id)
            return item.roi_id, people, moto, None, f"{item.roi_id}:{moto}"
        group = str(item.group_id)
        return None, people, None, group, group

    def _emit(self, entry, phase, reason=None):
        item, kind = entry.item, entry.kind
        roi, people, vehicle, group, subject = self._subjects(kind, item)
        assert self.offset is not None

        def utc(at):
            return datetime.fromtimestamp(at + self.offset, UTC).isoformat(timespec="milliseconds")

        entry.sequence += 1
        payload = {
            "schema_version": "1.0.0", "kind": kind, "lifecycle": phase, "sequence": entry.sequence,
            "occurrence_id": str(item.occurrence_id), "camera_session_id": self.session_id,
            "camera_id": self.camera_id, "roi_id": roi, "subject_key": subject,
            "person_track_ids": people, "vehicle_track_id": vehicle, "group_id": group,
            "present_since": utc(item.first_observed_at), "started_at": utc(item.started_at),
            "last_observed_at": utc(item.last_observed_at),
            "ended_at": utc(item.last_observed_at) if phase == "end" else None, "end_reason": reason,
            "observed_duration_ms": item.duration_ms, "risk_level": entry.risk_level,
            "media": {"snapshot_path": entry.snapshot_path, "clip_path": entry.clip_path},
            "config_checksum": entry.config_checksum,
        }
        self.redis.xadd(self.stream, {"payload": json.dumps(payload, separators=(",", ":"))})
        entry.last_sent = item.last_observed_at

    def _clip(self, entry):
        if not entry.clip_pending:
            return
        entry.clip_pending = False
        samples, entry.samples = entry.samples, []
        max_frames = floor(self.evidence["max_clip_seconds"] * EVIDENCE_FPS)
        samples = samples[:max_frames]
        if not samples:
            return
        filename = f"behaviors/{entry.item.occurrence_id}/clip.mp4"
        writer = None
        closed = False
        try:
            first = cv2.imdecode(np.frombuffer(samples[0][1], np.uint8), cv2.IMREAD_COLOR)
            height, width = first.shape[:2]
            writer = BrowserClipWriter(self.media, filename, (width, height), EVIDENCE_FPS)
            for _, data in samples:
                frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                if frame.shape[:2] != (height, width):
                    frame = cv2.resize(frame, (width, height))
                writer.write(frame)
            closed = True
            writer.close()
            entry.clip_path = filename
        except (OSError, ValueError, RuntimeError, cv2.error):
            logger.warning("Behavior clip could not be saved: %s", entry.item.occurrence_id)
        finally:
            if writer is not None and not closed:
                try:
                    writer.close(publish=False)
                except OSError:
                    logger.warning("Behavior clip encoder did not close cleanly")

    def accept(self, kind, changes, *, end_reason=None):
        for item in changes.ended:
            entry = self.active.pop(str(item.occurrence_id), None)
            if entry:
                entry.item = item
                self._clip(entry)
                self._emit(entry, "end", getattr(item, "end_reason", None) or end_reason or "observation_lost")
        for item in changes.started:
            identifier = str(item.occurrence_id)
            entry = self.active[identifier] = _Occurrence(
                kind, item, item.started_at, self.checksum, self.config["levels_by_kind"][kind]
            )
            if self.frame is not None:
                path = f"behaviors/{identifier}/snapshot.jpg"
                try:
                    atomic_write(self.media / path, jpeg(self.frame))
                    entry.snapshot_path = path
                except (OSError, cv2.error):
                    logger.warning("Behavior snapshot could not be saved: %s", identifier)
            if sum(state.clip_pending for state in self.active.values()) < MAX_PENDING_CLIPS:
                entry.samples = list(self.buffer)
                entry.clip_pending = True
            self._emit(entry, "start")
        for item in changes.visible:
            entry = self.active[str(item.occurrence_id)]
            entry.item = item
            clip_ready = entry.clip_pending and item.last_observed_at >= item.started_at + self.evidence["post_trigger_seconds"]
            if clip_ready:
                self._clip(entry)
            if clip_ready or item.last_observed_at - entry.last_sent >= self.config["history_update_seconds"]:
                self._emit(entry, "update")
            roi, people, vehicle, group, _ = self._subjects(kind, item)
            self.visible.append({"occurrence_id": str(item.occurrence_id), "kind": kind, "roi_id": roi,
                                 "people_count": len(people), "person_track_ids": people, "vehicle_track_id": vehicle,
                                 "group_id": group, "observed_duration_ms": item.duration_ms,
                                 "bbox": dict(zip(("x1", "y1", "x2", "y2"), item.bbox))})

    def publish_live(self, published):
        if published is None:
            return
        frame = published.metadata
        sequence = frame["frame_sequence"]
        path = f"live-v2/{self.camera_id}/{sequence % LIVE_SLOTS}.jpg"
        try:
            data = published.image_path.read_bytes()
            if not data.startswith(b"\xff\xd8"):
                raise OSError("Invalid JPEG")
            # Embed the identity in the same atomic file as its pixels so a reused slot cannot return a different image.
            marker = f"{self.session_id}:{sequence}".encode("ascii")
            atomic_write(self.media / path, data[:2] + b"\xff\xfe" + (len(marker)+2).to_bytes(2, "big") + marker + data[2:])
            metadata = {**frame, "schema_version": "2.0.0", "image_path": path, "behaviors": self.visible[:500]}
            self.redis.set(
                f"{self.live_prefix}:{self.camera_id}",
                json.dumps(metadata, separators=(",", ":")),
                ex=self.live_ttl_seconds,
            )
        except OSError:
            logger.warning("Live behavior frame could not be written")
