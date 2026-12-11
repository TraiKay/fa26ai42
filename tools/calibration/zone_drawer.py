"""Traffic-neutral polygon scale and persistence helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def calculate_scale_factors(
    video_width: int,
    video_height: int,
    canvas_width: int,
    canvas_height: int,
) -> tuple[float, float]:
    """Calculate canvas-to-video scale factors."""

    if min(video_width, video_height, canvas_width, canvas_height) <= 0:
        raise ValueError("video and canvas dimensions must be positive")
    return video_width / canvas_width, video_height / canvas_height


def scale_point_to_video(
    canvas_x: float,
    canvas_y: float,
    scale_x: float,
    scale_y: float,
    video_width: int,
    video_height: int,
) -> tuple[int, int]:
    """Scale and clamp a canvas point to video coordinates."""

    video_x = max(0, min(video_width, round(canvas_x * scale_x)))
    video_y = max(0, min(video_height, round(canvas_y * scale_y)))
    return int(video_x), int(video_y)


def scale_point_to_canvas(
    video_x: int,
    video_y: int,
    scale_x: float,
    scale_y: float,
) -> tuple[float, float]:
    """Scale a video point to canvas coordinates."""

    if scale_x == 0 or scale_y == 0:
        raise ValueError("scale factors cannot be zero")
    return video_x / scale_x, video_y / scale_y


def parse_canvas_polygons(
    canvas_json: dict[str, Any],
    scale_x: float,
    scale_y: float,
    video_width: int,
    video_height: int,
) -> list[list[list[int]]]:
    """Parse Fabric-style path/polygon objects into video coordinates."""

    polygons: list[list[list[int]]] = []
    for canvas_object in canvas_json.get("objects", []):
        object_type = canvas_object.get("type")
        canvas_points: list[tuple[float, float]] = []
        if object_type == "path":
            canvas_points = [
                (float(command[1]), float(command[2]))
                for command in canvas_object.get("path", [])
                if len(command) >= 3 and command[0] in {"M", "L"}
            ]
        elif object_type == "polygon":
            left = float(canvas_object.get("left", 0))
            top = float(canvas_object.get("top", 0))
            canvas_points = [
                (left + float(point.get("x", 0)), top + float(point.get("y", 0)))
                for point in canvas_object.get("points", [])
            ]

        if len(canvas_points) >= 3:
            polygons.append(
                [
                    list(
                        scale_point_to_video(
                            x,
                            y,
                            scale_x,
                            scale_y,
                            video_width,
                            video_height,
                        )
                    )
                    for x, y in canvas_points
                ]
            )
    return polygons


def format_polygon_as_json(polygons: list[list[list[int]]]) -> str:
    """Serialize polygons as readable JSON."""

    return json.dumps(polygons, ensure_ascii=False, indent=2)


def calculate_canvas_size(
    video_width: int,
    video_height: int,
    max_width: int = 800,
) -> tuple[int, int]:
    """Calculate a canvas size while preserving aspect ratio."""

    if min(video_width, video_height, max_width) <= 0:
        raise ValueError("dimensions must be positive")
    canvas_width = min(video_width, max_width)
    return canvas_width, round(canvas_width * video_height / video_width)


def load_zones(config_path: str | Path) -> dict[str, dict[str, Any]]:
    """Load zones from a JSON-compatible YAML file."""

    path = Path(config_path)
    if not path.exists():
        return {}
    content = json.loads(path.read_text(encoding="utf-8"))
    zones = content.get("zones", {})
    if not isinstance(zones, dict):
        raise ValueError("zones must be an object keyed by zone ID")
    return zones


def save_zone(config_path: str | Path, zone_id: str, zone: dict[str, Any]) -> None:
    """Create or replace one security ROI in JSON-compatible YAML."""

    if len(zone.get("polygon", [])) < 3:
        raise ValueError("zone polygon must have at least three vertices")
    path = Path(config_path)
    content: dict[str, Any] = {}
    if path.exists():
        content = json.loads(path.read_text(encoding="utf-8"))
    content.setdefault("zones", {})[zone_id] = zone
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def update_zone_polygon(
    config_path: str | Path,
    zone_id: str,
    polygon: list[list[int]],
) -> None:
    """Update only polygon coordinates of an existing zone."""

    if len(polygon) < 3:
        raise ValueError("zone polygon must have at least three vertices")
    path = Path(config_path)
    content = json.loads(path.read_text(encoding="utf-8"))
    try:
        content["zones"][zone_id]["polygon"] = polygon
    except KeyError as error:
        raise KeyError(f"unknown zone_id: {zone_id}") from error
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
