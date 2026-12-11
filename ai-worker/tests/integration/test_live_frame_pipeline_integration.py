from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import cv2
import numpy as np

from app.live.live_frame_publisher import LiveFramePublisher, LiveFramePublisherConfig
from app.pipeline import PipelineFrameResult
from app.tracking.track_state_manager import (
    FrameTrackState,
    SemanticEntity,
    TrackSnapshot,
)


class RecordingRedis:
    def __init__(self) -> None:
        self.key: str | None = None
        self.value: str | None = None

    def set(self, key: str, value: str) -> bool:
        self.key = key
        self.value = value
        return True


def person_moto_result() -> PipelineFrameResult:
    track = TrackSnapshot(
        canonical_id=27,
        bbox=(-5.0, -10.0, 30.0, 40.0),
        confidence=0.93,
        stable_class_id=0,
        stable_class_name="moto",
        group="two_wheelers",
        foot_point=(12.0, 40.0),
        class_votes={0: 5},
        raw_track_ids=frozenset({40}),
    )
    entity = SemanticEntity(
        canonical_id=27,
        semantic_class="person_moto",
        group="two_wheelers",
        bbox=(-5.0, -10.0, 30.0, 40.0),
        foot_point=(12.0, 40.0),
        confidence=0.91,
        member_canonical_ids=(13, 27),
    )
    return PipelineFrameResult(
        frame_number=42,
        observed_at=100.0,
        detection_count=2,
        state=FrameTrackState(tracks=(track,), entities=(entity,)),
        roi_matches=(),
    )


def test_pipeline_result_writes_jpeg_and_contract_metadata_without_redis_binary(
    tmp_path: Path,
) -> None:
    camera_id = UUID("11111111-1111-4111-8111-111111111111")
    session_id = UUID("44444444-4444-4444-8444-444444444444")
    redis = RecordingRedis()
    publisher = LiveFramePublisher(
        redis,
        LiveFramePublisherConfig(tmp_path, "live-frame-v1", 5.0, 90),
        camera_id=camera_id,
        camera_session_id=session_id,
        clock=lambda: 1.0,
    )
    frame = np.zeros((30, 20, 3), dtype=np.uint8)

    result = publisher.publish(
        frame,
        person_moto_result(),
        captured_at=datetime(2026, 11, 4, 8, 15, 30, 120000, tzinfo=UTC),
    )

    assert result is not None
    assert redis.key == f"live-frame-v1:{camera_id}"
    assert isinstance(redis.value, str)
    metadata = json.loads(redis.value)
    assert metadata == result.metadata
    assert metadata["schema_version"] == "1.0.0"
    assert metadata["camera_id"] == str(camera_id)
    assert metadata["camera_session_id"] == str(session_id)
    assert metadata["frame_sequence"] == 42
    assert metadata["captured_at"] == "2026-11-04T08:15:30.120Z"
    assert metadata["source"] == {"width": 20, "height": 30}
    assert metadata["image_path"] == f"live/{camera_id}/latest.jpg"
    assert metadata["objects"] == [
        {
            "canonical_track_id": f"{session_id}:27",
            "class_id": 0,
            "class_name": "moto",
            "group": "two_wheelers",
            "semantic_class": "person_moto",
            "confidence": 0.91,
            "bbox": {"x1": 0.0, "y1": 0.0, "x2": 20.0, "y2": 30.0},
            "foot_point": {"x": 12.0, "y": 30.0},
        }
    ]
    assert "base64" not in redis.value.lower()
    assert "image_bytes" not in redis.value

    image_path = tmp_path / metadata["image_path"]
    assert image_path == result.image_path
    decoded = cv2.imread(str(image_path))
    assert decoded is not None
    assert decoded.shape[:2] == (30, 20)
