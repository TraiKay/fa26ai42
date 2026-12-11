"""Read a few representative frames from explicit videos to choose a smoke fixture."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

AI_WORKER_ROOT = Path(__file__).resolve().parents[1]
REUSE_PROJECT_ROOT = AI_WORKER_ROOT.parent
sys.path.insert(0, str(AI_WORKER_ROOT))
os.environ.setdefault("YOLO_CONFIG_DIR", str(AI_WORKER_ROOT / ".runtime" / "ultralytics"))

import cv2
import torch

from app.config.ai_config import load_ai_config, resolve_device
from app.detection.detector import UltralyticsDetector
from app.detection.model_chain import ModelChain


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("videos", nargs="+", type=Path)
    args = parser.parse_args()
    config = load_ai_config(REUSE_PROJECT_ROOT / "config" / "ai.yaml")
    device = resolve_device(config.detector.device, torch.cuda.is_available())
    detector = ModelChain(config.model_chain, REUSE_PROJECT_ROOT).load_first_ready(
        lambda _name, path: UltralyticsDetector(
            str(path),
            config.class_names,
            config.detector.confidence_threshold,
            config.detector.iou_threshold,
            device,
        )
    ).value
    reports: list[dict[str, object]] = []
    for video_path in args.videos:
        capture = cv2.VideoCapture(str(video_path))
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        indices = sorted({0, frame_count // 4, frame_count // 2, 3 * frame_count // 4, max(0, frame_count - 1)})
        classes: Counter[str] = Counter()
        sampled = 0
        for index in indices:
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            success, frame = capture.read()
            if not success:
                continue
            sampled += 1
            classes.update(detection.class_name for detection in detector.detect(frame))
        capture.release()
        reports.append(
            {
                "video": str(video_path.resolve()),
                "frame_count": frame_count,
                "sampled_frames": sampled,
                "detections": sum(classes.values()),
                "classes": dict(sorted(classes.items())),
            }
        )
    print(json.dumps(reports, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
