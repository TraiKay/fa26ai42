from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

AI_WORKER_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_WORKER_ROOT))

import numpy as np
from redis import Redis

from app.live.live_frame_publisher import LiveFramePublisher, LiveFramePublisherConfig
from app.pipeline import PipelineFrameResult
from app.tracking.track_state_manager import FrameTrackState


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Publish one synthetic live frame through a real Redis connection."
    )
    parser.add_argument("--output-root", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    redis_url = os.getenv("TEST_REDIS_URL")
    if not redis_url:
        raise RuntimeError("TEST_REDIS_URL is required for live-frame smoke")

    arguments = parse_arguments()
    output_root = arguments.output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    camera_id = UUID("11111111-1111-4111-8111-111111111111")
    session_id = UUID("44444444-4444-4444-8444-444444444444")
    redis = Redis.from_url(redis_url, decode_responses=True, protocol=2)
    publisher = LiveFramePublisher(
        redis,
        LiveFramePublisherConfig(
            media_root=output_root / "media",
            redis_key_prefix="live-frame-v1-smoke",
            max_publish_fps=5.0,
            jpeg_quality=90,
        ),
        camera_id=camera_id,
        camera_session_id=session_id,
    )
    published_key: str | None = None
    pipeline_result = PipelineFrameResult(
        frame_number=1,
        observed_at=1.0,
        detection_count=0,
        state=FrameTrackState(tracks=(), entities=()),
        roi_matches=(),
    )

    try:
        result = publisher.publish(
            np.zeros((48, 64, 3), dtype=np.uint8),
            pipeline_result,
            captured_at=datetime(2026, 11, 4, 8, 15, 30, 120000, tzinfo=UTC),
        )
        if result is None:
            raise RuntimeError("first live frame was unexpectedly rate-limited")
        published_key = result.redis_key
        stored = redis.get(result.redis_key)
        if not isinstance(stored, str):
            raise RuntimeError("Redis live frame value must be decoded JSON text")
        if json.loads(stored) != result.metadata:
            raise RuntimeError("Redis live frame metadata differs from publisher result")
        metadata_path = output_root / "live-frame-v1.json"
        metadata_path.write_text(
            json.dumps(result.metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"PASS live-frame Redis JSON: {metadata_path}")
        print(f"PASS live-frame JPEG: {result.image_path}")
        return 0
    finally:
        if published_key is not None:
            redis.delete(published_key)
        redis.close()


if __name__ == "__main__":
    raise SystemExit(main())
