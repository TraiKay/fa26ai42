"""Event snapshot cropper derived from the old violation evidence cropper."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from app.geometry.geometry import Bbox


class EvidenceCropper:
    """Write bounded event snapshots grouped by event ID."""

    def __init__(
        self,
        output_dir: str | Path,
        padding: int = 30,
        minimum_size: int = 50,
        maximum_snapshots_per_event: int = 1,
        enabled: bool = True,
    ) -> None:
        if padding < 0 or minimum_size <= 0 or maximum_snapshots_per_event <= 0:
            raise ValueError("invalid evidence cropper limits")
        self.output_dir = Path(output_dir)
        self.padding = padding
        self.minimum_size = minimum_size
        self.maximum_snapshots_per_event = maximum_snapshots_per_event
        self.enabled = enabled
        self._counts: dict[str, int] = {}

    def save_snapshot(
        self,
        frame: np.ndarray,
        bbox: Bbox,
        event_id: str,
        observed_at_ms: int,
    ) -> str | None:
        """Crop and save one JPEG, returning its path or None when skipped."""

        if not self.enabled or self._counts.get(event_id, 0) >= self.maximum_snapshots_per_event:
            return None
        try:
            import cv2
        except ImportError as error:
            raise RuntimeError("OpenCV is required to save event snapshots") from error

        height, width = frame.shape[:2]
        x1 = max(0, int(bbox[0]) - self.padding)
        y1 = max(0, int(bbox[1]) - self.padding)
        x2 = min(width, int(bbox[2]) + self.padding)
        y2 = min(height, int(bbox[3]) + self.padding)
        if x2 - x1 < self.minimum_size or y2 - y1 < self.minimum_size:
            return None

        event_dir = self.output_dir / event_id
        event_dir.mkdir(parents=True, exist_ok=True)
        output_path = event_dir / f"snapshot-{observed_at_ms}.jpg"
        if not cv2.imwrite(str(output_path), frame[y1:y2, x1:x2]):
            raise OSError(f"failed to write snapshot: {output_path}")
        self._counts[event_id] = self._counts.get(event_id, 0) + 1
        return str(output_path)

    def reset(self) -> None:
        """Clear in-memory per-event counters."""

        self._counts.clear()
