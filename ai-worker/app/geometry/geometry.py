"""Pure geometry functions reused from the traffic project."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

Point = tuple[float, float]
Bbox = tuple[float, float, float, float]


def _point_on_segment(point: Point, start: Point, end: Point, epsilon: float = 1e-9) -> bool:
    """Return whether a point lies on a closed line segment."""

    px, py = point
    x1, y1 = start
    x2, y2 = end
    cross = (px - x1) * (y2 - y1) - (py - y1) * (x2 - x1)
    if abs(cross) > epsilon:
        return False
    return (
        min(x1, x2) - epsilon <= px <= max(x1, x2) + epsilon
        and min(y1, y2) - epsilon <= py <= max(y1, y2) + epsilon
    )


def point_in_polygon(point: Point, polygon: Sequence[Point]) -> bool:
    """Return True only when point is strictly inside a valid polygon.

    Points on an edge are outside. This preserves the old Shapely ``contains``
    behavior without keeping Shapely at the geometry seam.
    """

    if len(polygon) < 3:
        return False

    inside = False
    previous = polygon[-1]
    for current in polygon:
        if _point_on_segment(point, previous, current):
            return False
        px, py = point
        x1, y1 = previous
        x2, y2 = current
        crosses_y = (y1 > py) != (y2 > py)
        if crosses_y:
            intersection_x = (x2 - x1) * (py - y1) / (y2 - y1) + x1
            if px < intersection_x:
                inside = not inside
        previous = current
    return inside


def point_in_polygon_numpy(point: Point, polygon: np.ndarray) -> bool:
    """NumPy-array adapter for :func:`point_in_polygon`."""

    if polygon.ndim != 2 or polygon.shape[1] != 2:
        raise ValueError("polygon must have shape (N, 2)")
    return point_in_polygon(point, [tuple(map(float, vertex)) for vertex in polygon])


def calculate_direction_vector(current_point: Point, past_point: Point) -> np.ndarray:
    """Calculate the vector from a past point to the current point."""

    return np.asarray(current_point, dtype=float) - np.asarray(past_point, dtype=float)


def calculate_angle_degrees(vector: np.ndarray) -> float:
    """Calculate image-coordinate angle in degrees in the range [0, 360)."""

    return float(np.degrees(np.arctan2(vector[1], vector[0])) % 360)


def angle_difference(angle1: float, angle2: float) -> float:
    """Return the shortest absolute difference between two angles."""

    difference = abs(angle1 - angle2) % 360
    return min(difference, 360 - difference)


def is_direction_valid(movement_angle: float, valid_angle: float, tolerance: float) -> bool:
    """Return whether two angles differ by no more than tolerance."""

    return angle_difference(movement_angle, valid_angle) <= tolerance


def get_bbox_anchor(bbox: Bbox, anchor_type: str = "bottom_center") -> Point:
    """Return a named anchor from an xyxy bounding box."""

    x1, y1, x2, y2 = bbox
    anchors = {
        "bottom_center": ((x1 + x2) / 2, y2),
        "center": ((x1 + x2) / 2, (y1 + y2) / 2),
        "top_center": ((x1 + x2) / 2, y1),
    }
    try:
        return anchors[anchor_type]
    except KeyError as error:
        raise ValueError(f"unsupported anchor type: {anchor_type}") from error


def _bbox_intersection(box1: Bbox, box2: Bbox) -> float:
    intersection_width = max(0.0, min(box1[2], box2[2]) - max(box1[0], box2[0]))
    intersection_height = max(0.0, min(box1[3], box2[3]) - max(box1[1], box2[1]))
    return intersection_width * intersection_height


def _bbox_area(box: Bbox) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def calculate_iou(box1: Bbox, box2: Bbox) -> float:
    """Calculate intersection over union for two xyxy bounding boxes."""

    intersection = _bbox_intersection(box1, box2)
    union = _bbox_area(box1) + _bbox_area(box2) - intersection
    return 0.0 if union <= 0 else intersection / union


def calculate_overlap_ratio(box1: Bbox, box2: Bbox) -> float:
    """Calculate intersection over the smaller box area for two xyxy bounding boxes."""

    intersection = _bbox_intersection(box1, box2)
    smaller_area = min(_bbox_area(box1), _bbox_area(box2))
    return 0.0 if smaller_area <= 0 else intersection / smaller_area
