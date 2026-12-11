"""Run the real detector, ByteTrack and state pipeline on a short MP4 prefix."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

AI_WORKER_ROOT = Path(__file__).resolve().parents[1]
REUSE_PROJECT_ROOT = AI_WORKER_ROOT.parent
sys.path.insert(0, str(AI_WORKER_ROOT))
os.environ.setdefault(
    "YOLO_CONFIG_DIR",
    str(AI_WORKER_ROOT / ".runtime" / "ultralytics"),
)

import torch

from app.config.ai_config import load_ai_config, resolve_device
from app.detection.detector import UltralyticsDetector
from app.detection.model_chain import ModelChain
from app.pipeline import AIPipeline
from app.tracking.track_state_manager import PersonMotoRules, TrackStateManager
from app.tracking.tracker import ByteTrackTracker
from app.video.source import MP4VideoSource
from app.zones.zone_manager import ZoneManager

DEFAULT_VIDEO = (
    REUSE_PROJECT_ROOT
    / "media"
    / "samples"
    / "BEN DINH CAM 102_2026_01_21_8PM_22_20.mp4"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", type=Path, default=DEFAULT_VIDEO)
    parser.add_argument("--max-frames", type=int, default=60)
    parser.add_argument("--sample-limit", type=int, default=10)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.max_frames < 1:
        raise ValueError("--max-frames must be positive")
    config = load_ai_config(REUSE_PROJECT_ROOT / "config" / "ai.yaml")
    device = resolve_device(config.detector.device, torch.cuda.is_available())
    model_chain = ModelChain(config.model_chain, REUSE_PROJECT_ROOT)
    loaded = model_chain.load_first_ready(
        lambda _name, path: UltralyticsDetector(
            model_path=str(path),
            class_names=config.class_names,
            confidence_threshold=config.detector.confidence_threshold,
            iou_threshold=config.detector.iou_threshold,
            device=device,
        )
    )
    tracker = ByteTrackTracker(
        class_names=config.class_names,
        track_high_threshold=config.tracker.track_high_threshold,
        track_low_threshold=config.tracker.track_low_threshold,
        new_track_threshold=config.tracker.new_track_threshold,
        track_buffer_frames=config.tracker.track_buffer_frames,
        match_threshold=config.tracker.match_threshold,
    )
    association = config.association.person_moto
    state_manager = TrackStateManager(
        class_names=config.class_names,
        class_groups=config.class_groups,
        class_vote_window=config.tracker.class_vote_window,
        id_recovery_window_frames=config.tracker.id_recovery_window_frames,
        id_recovery_iou_threshold=config.tracker.id_recovery_iou_threshold,
        id_recovery_distance_pixels=config.tracker.id_recovery_distance_pixels,
        person_moto_rules=PersonMotoRules(
            enabled=association.enabled,
            max_distance_pixels=association.max_distance_pixels,
            minimum_overlap_ratio=association.minimum_overlap_ratio,
            confirmation_frames=association.confirmation_frames,
            release_frames=association.release_frames,
        ),
    )
    pipeline = AIPipeline(loaded.value, tracker, state_manager, ZoneManager([]))

    detections_total = 0
    tracks_total = 0
    unique_canonical_ids: set[int] = set()
    stable_classes: Counter[str] = Counter()
    semantic_classes: Counter[str] = Counter()
    nonempty_frames: list[dict[str, object]] = []
    processed_frames = 0
    started = time.perf_counter()
    with MP4VideoSource(args.video) as source:
        while processed_frames < args.max_frames:
            packet = source.read()
            if packet is None:
                break
            result = pipeline.process_frame(
                packet.frame,
                frame_number=packet.frame_number,
                observed_at=packet.source_time_seconds,
            )
            processed_frames += 1
            detections_total += result.detection_count
            tracks_total += len(result.state.tracks)
            unique_canonical_ids.update(
                track.canonical_id for track in result.state.tracks
            )
            stable_classes.update(
                track.stable_class_name for track in result.state.tracks
            )
            semantic_classes.update(
                entity.semantic_class for entity in result.state.entities
            )
            if result.state.tracks and len(nonempty_frames) < args.sample_limit:
                nonempty_frames.append(
                    {
                        "frame_number": result.frame_number,
                        "source_time_seconds": result.observed_at,
                        "tracks": [
                            {
                                "canonical_id": track.canonical_id,
                                "stable_class": track.stable_class_name,
                                "raw_track_ids": sorted(track.raw_track_ids),
                            }
                            for track in result.state.tracks
                        ],
                        "entities": [
                            {
                                "canonical_id": entity.canonical_id,
                                "semantic_class": entity.semantic_class,
                                "member_canonical_ids": entity.member_canonical_ids,
                            }
                            for entity in result.state.entities
                        ],
                    }
                )

    elapsed = time.perf_counter() - started
    report = {
        "video": str(args.video.resolve()),
        "model": loaded.candidate.name,
        "device": device,
        "processed_frames": processed_frames,
        "elapsed_seconds": round(elapsed, 3),
        "observed_processing_fps": round(processed_frames / elapsed, 3) if elapsed else None,
        "detection_observations": detections_total,
        "tracked_observations": tracks_total,
        "unique_canonical_track_count": len(unique_canonical_ids),
        "stable_class_observations": dict(sorted(stable_classes.items())),
        "semantic_entity_observations": dict(sorted(semantic_classes.items())),
        "sample_nonempty_frames": nonempty_frames,
        "limitations": [
            "The sample has no ground-truth boxes or track identities.",
            "Observed FPS is a local smoke measurement, not a benchmark.",
            "An empty person_moto count does not evaluate association accuracy.",
        ],
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    if processed_frames == 0:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
