from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pytest

from app.tracking.tracker import TrackedObject
from app.visualization.visualizer import (
    EventOverlay,
    ROI_ZONE_COLORS_BGR,
    Visualizer,
)
from app.zones.zone_manager import Zone, ZoneManager


def _make_zone(zone_id: str, rule_type: str) -> Zone:
    return Zone(
        zone_id=zone_id,
        name=f"Zone {rule_type}",
        rule_type=rule_type,  # type: ignore[arg-type]
        polygon=((10.0, 10.0), (80.0, 10.0), (80.0, 80.0), (10.0, 80.0)),
        groups_watched=frozenset() if rule_type == "restricted" else frozenset({"people"}),
        groups_forbidden=frozenset({"people"}) if rule_type == "restricted" else frozenset(),
    )


def _track(track_id: int, offset: int = 0) -> TrackedObject:
    x1, y1, x2, y2 = 20.0 + offset, 20.0, 50.0 + offset, 60.0
    return TrackedObject(
        track_id=track_id,
        bbox=(x1, y1, x2, y2),
        confidence=0.9,
        class_id=3,
        class_name="person",
        foot_point=((x1 + x2) / 2.0, y2),
    )


def test_visualizer_applies_unified_bgr_colors_and_violation_priority() -> None:
    manager = ZoneManager([_make_zone("r1", "intrusion"), _make_zone("r2", "loitering")])
    vis = Visualizer(manager)
    frame = np.zeros((100, 160, 3), dtype=np.uint8)
    tracks = [_track(1, 0), _track(2, 40), _track(3, 80)]
    events = {
        "2": [EventOverlay("s:2", "loitering", "MEDIUM")],
        "3": [
            EventOverlay("s:3", "gathering", "HIGH"),
            EventOverlay("s:3", "intrusion", "CRITICAL"),
        ],
    }

    with (
        patch("cv2.polylines") as mock_poly,
        patch("cv2.rectangle") as mock_rect,
    ):
        output = vis.draw_frame(frame, tracks, events)

    assert output.shape == frame.shape
    roi_colors = [call.args[3] for call in mock_poly.call_args_list]
    assert roi_colors == [ROI_ZONE_COLORS_BGR["intrusion"], ROI_ZONE_COLORS_BGR["loitering"]]

    bbox_colors = [call.args[3] for call in mock_rect.call_args_list]
    assert bbox_colors == [
        vis.normal_color,   # Track 1: normal (#67f5c2 -> (194, 245, 103))
        vis.warning_color,  # Track 2: loitering (#ffd34f -> (79, 211, 255))
        vis.event_color,    # Track 3: gathering + intrusion -> red (#c62839 -> (57, 40, 198))
    ]


def test_visualizer_rejects_invalid_opacity() -> None:
    with pytest.raises(ValueError, match="zone_opacity"):
        Visualizer(ZoneManager([]), zone_opacity=1.5)
