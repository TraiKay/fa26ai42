"""Reusable image helpers extracted from the old Streamlit calibration page."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np


def get_first_frame(video_path: str | Path) -> tuple[np.ndarray | None, int, int]:
    """Read the first video frame without importing OpenCV at module load."""

    try:
        import cv2
    except ImportError as error:
        raise RuntimeError("OpenCV is required to read video frames") from error

    capture = cv2.VideoCapture(str(video_path))
    try:
        success, frame = capture.read()
        if not success or frame is None:
            return None, 0, 0
        height, width = frame.shape[:2]
        return frame, width, height
    finally:
        capture.release()


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """Convert #RRGGBB to an RGB tuple."""

    value = hex_color.removeprefix("#")
    if len(value) != 6:
        raise ValueError("hex color must use RRGGBB format")
    return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))


def draw_polygon_on_image(
    image: np.ndarray,
    polygon: Sequence[tuple[int, int]],
    color: tuple[int, int, int],
    width: int = 3,
) -> np.ndarray:
    """Draw a polygon on a copy of an RGB image using Pillow."""

    try:
        from PIL import Image, ImageDraw
    except ImportError as error:
        raise RuntimeError("Pillow is required to draw calibration overlays") from error

    output = Image.fromarray(image.copy())
    drawer = ImageDraw.Draw(output)
    points = list(polygon)
    if len(points) >= 3:
        drawer.line(points + [points[0]], fill=color, width=width)
    return np.asarray(output)


def transform_zone(
    zone: dict[str, Any],
    scale_x: float,
    scale_y: float,
) -> dict[str, Any]:
    """Transform stored video polygon coordinates to canvas coordinates."""

    transformed = dict(zone)
    transformed["polygon"] = [
        [x / scale_x, y / scale_y] for x, y in zone.get("polygon", [])
    ]
    return transformed
