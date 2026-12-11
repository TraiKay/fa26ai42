"""OpenCV video writer adapter derived from the old output module."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np


class VideoWriter:
    """Own one OpenCV writer and enforce start/write/stop ordering."""

    def __init__(self, output_dir: str | Path, codec: str = "mp4v") -> None:
        if len(codec) != 4:
            raise ValueError("codec must contain exactly four characters")
        self.output_dir = Path(output_dir)
        self.codec = codec
        self._writer: Any | None = None
        self.output_path: Path | None = None

    def start(
        self,
        relative_path: str | Path,
        frame_size: tuple[int, int],
        fps: float,
    ) -> Path:
        """Open a new writer under output_dir."""

        if self._writer is not None:
            raise RuntimeError("video writer is already started")
        if fps <= 0 or min(frame_size) <= 0:
            raise ValueError("fps and frame dimensions must be positive")
        try:
            import cv2
        except ImportError as error:
            raise RuntimeError("OpenCV is required to write video") from error

        output_path = (self.output_dir / relative_path).resolve()
        if self.output_dir.resolve() not in output_path.parents:
            raise ValueError("relative_path must remain inside output_dir")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        writer = cv2.VideoWriter(
            str(output_path),
            cv2.VideoWriter_fourcc(*self.codec),
            fps,
            frame_size,
        )
        if not writer.isOpened():
            writer.release()
            raise OSError(f"failed to open video writer: {output_path}")
        self._writer = writer
        self.output_path = output_path
        return output_path

    def write_frame(self, frame: np.ndarray) -> None:
        """Write one BGR frame."""

        if self._writer is None:
            raise RuntimeError("video writer has not been started")
        self._writer.write(frame)

    def stop(self) -> Path | None:
        """Release the writer and return its output path."""

        if self._writer is not None:
            self._writer.release()
            self._writer = None
        return self.output_path

    def __enter__(self) -> "VideoWriter":
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self.stop()
