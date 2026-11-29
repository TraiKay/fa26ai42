"""Deterministic Task 04 smoke using real video frames and controlled observations."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

AI_WORKER_ROOT = Path(__file__).resolve().parents[1]
REUSE_PROJECT_ROOT = AI_WORKER_ROOT.parent
sys.path.insert(0, str(AI_WORKER_ROOT))

import cv2

from app.config.events_config import load_events_config
from app.events.security_event_engine import (
    EventFrame,
    EventObservation,
    SecurityEventEngine,
)
from app.media.evidence_manager import EvidenceManager
from app.video.source import MP4VideoSource
from app.zones.zone_manager import Zone

CAMERA_ID = "018f479c-d3dc-7a14-9364-f11e0fc51ea1"
ROI_ID = "018f479e-0864-7598-84c8-0377efb313f0"
DEFAULT_VIDEO = (
    REUSE_PROJECT_ROOT
    / "media"
    / "samples"
    / "BEN DINH CAM 102_2026_01_15_6AM_46_27.mp4"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", type=Path, default=DEFAULT_VIDEO)
    parser.add_argument("--output-root", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_root = (
        args.output_root.resolve()
        if args.output_root is not None
        else (AI_WORKER_ROOT / ".runtime" / f"task04-smoke-{uuid4()}").resolve()
    )
    try:
        output_relative = output_root.relative_to(REUSE_PROJECT_ROOT)
    except ValueError as error:
        raise ValueError("--output-root must be inside reuse_project") from error
    output_root.mkdir(parents=True, exist_ok=False)

    metadata_capture = cv2.VideoCapture(str(args.video))
    source_fps = metadata_capture.get(cv2.CAP_PROP_FPS)
    metadata_capture.release()
    if source_fps <= 0:
        raise RuntimeError("sample video has no valid FPS metadata")

    config = load_events_config(REUSE_PROJECT_ROOT / "config" / "events.yaml")
    smoke_media = replace(
        config.media,
        relative_root=output_relative / "media" / "events",
    )
    config = replace(config, media=smoke_media)
    event_id = str(uuid4())
    engine = SecurityEventEngine(config, event_id_factory=lambda: event_id)
    evidence = EvidenceManager(REUSE_PROJECT_ROOT, config.media, source_fps=source_fps)
    zone = Zone(
        zone_id=ROI_ID,
        name="ROI kiểm thử Task 04",
        rule_type="intrusion",
        polygon=((0.0, 0.0), (320.0, 0.0), (320.0, 180.0), (0.0, 180.0)),
        groups_watched=frozenset({"people"}),
    )
    observation = EventObservation(
        zone=zone,
        canonical_track_id="task04-smoke-track-1",
        class_id=3,
        class_name="person",
        group="people",
        confidence=0.9,
        bbox=(80.0, 40.0, 160.0, 160.0),
        foot_point=(120.0, 160.0),
        semantic_class="person",
    )

    base_timestamp = 1_800_000_000.0
    enriched_transitions = []
    with MP4VideoSource(args.video) as source:
        while True:
            packet = source.read()
            if packet is None:
                break
            resized = cv2.resize(packet.frame, (320, 180))
            source_timestamp = base_timestamp + packet.source_time_seconds
            evidence.observe_frame(CAMERA_ID, source_timestamp, resized)
            controlled_present = 6.0 <= packet.source_time_seconds <= 9.0
            event_frame = EventFrame(
                camera_id=CAMERA_ID,
                observed_at=source_timestamp,
                observations=(observation,) if controlled_present else (),
            )
            for transition in engine.process_frame(event_frame):
                enriched_transitions.append(evidence.handle_transition(transition))
            if packet.source_time_seconds >= 17.0:
                break
    evidence.flush()

    by_lifecycle = {
        item.payload["lifecycle"]: item.payload
        for item in enriched_transitions
    }
    if set(by_lifecycle) != {"start", "end"}:
        raise RuntimeError(
            f"expected exactly start/end transitions, got {sorted(by_lifecycle)}"
        )
    start_path = output_root / "event-start.json"
    end_path = output_root / "event-end.json"
    start_path.write_text(
        json.dumps(by_lifecycle["start"], indent=2, sort_keys=True),
        encoding="utf-8",
    )
    end_path.write_text(
        json.dumps(by_lifecycle["end"], indent=2, sort_keys=True),
        encoding="utf-8",
    )
    snapshot_path = REUSE_PROJECT_ROOT / by_lifecycle["start"]["media"]["snapshot_path"]
    clip_path = REUSE_PROJECT_ROOT / by_lifecycle["end"]["media"]["clip_path"]
    if not snapshot_path.is_file() or not clip_path.is_file():
        raise RuntimeError("smoke evidence files were not created")
    clip_capture = cv2.VideoCapture(str(clip_path))
    clip_frames = int(clip_capture.get(cv2.CAP_PROP_FRAME_COUNT))
    clip_fps = clip_capture.get(cv2.CAP_PROP_FPS)
    clip_capture.release()
    clip_duration = clip_frames / clip_fps if clip_fps > 0 else 0
    if not 13 <= clip_duration <= 15.5:
        raise RuntimeError(f"unexpected smoke clip duration: {clip_duration}")

    report = {
        "event_id": event_id,
        "lifecycles": [item.payload["lifecycle"] for item in enriched_transitions],
        "video": str(args.video.resolve()),
        "controlled_observation": {
            "class_name": "person",
            "present_from_source_second": 6.0,
            "present_until_source_second": 9.0,
            "note": "Synthetic schedule over real frames; not an event-accuracy evaluation.",
        },
        "snapshot_path": str(snapshot_path),
        "clip_path": str(clip_path),
        "clip_frames": clip_frames,
        "clip_fps": clip_fps,
        "clip_duration_seconds": clip_duration,
        "event_start_fixture": str(start_path),
        "event_end_fixture": str(end_path),
    }
    report_path = output_root / "report.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
