"""Security overlay candidate extracted from the old traffic visualizer."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.tracking.tracker import TrackedObject
from app.zones.zone_manager import ZoneManager


@dataclass(frozen=True, slots=True)
class EventOverlay:
    """Small display-only event view; it does not own event rules."""

    canonical_track_id: str
    event_type: str
    risk_level: str


WARNING_TYPES = frozenset(("loitering", "long_presence", "person_near_moto", "gathering"))
VIOLATION_TYPES = frozenset(("intrusion", "restricted"))
ROI_ZONE_COLORS_BGR: dict[str, tuple[int, int, int]] = {
    "intrusion": (216, 123, 43),
    "restricted": (122, 48, 181),
    "loitering": (127, 133, 18),
}


class Visualizer:
    """Draw configured zones, tracked objects and active event labels."""

    def __init__(
        self,
        zone_manager: ZoneManager,
        zone_opacity: float = 0.25,
        normal_color: tuple[int, int, int] = (194, 245, 103),
        warning_color: tuple[int, int, int] = (79, 211, 255),
        event_color: tuple[int, int, int] = (57, 40, 198),
    ) -> None:
        if not 0 <= zone_opacity <= 1:
            raise ValueError("zone_opacity must be in the range 0..1")
        self.zone_manager = zone_manager
        self.zone_opacity = zone_opacity
        self.normal_color = normal_color
        self.warning_color = warning_color
        self.event_color = event_color

    def draw_frame(
        self,
        frame: np.ndarray,
        tracked_objects: list[TrackedObject],
        events_by_track: dict[str, list[EventOverlay]] | None = None,
    ) -> np.ndarray:
        """Return a copy of frame with security overlays."""

        try:
            import cv2
        except ImportError as error:
            raise RuntimeError("OpenCV is required to draw overlays") from error

        output = frame.copy()
        overlay = output.copy()
        for zone in self.zone_manager.zones.values():
            polygon = zone.np_polygon.astype(np.int32).reshape((-1, 1, 2))
            color = ROI_ZONE_COLORS_BGR.get(zone.rule_type, self.warning_color)
            cv2.fillPoly(overlay, [polygon], color)
            cv2.polylines(output, [polygon], True, color, 2)
            x, y = polygon[0][0]
            cv2.putText(
                output,
                f"{zone.name} [{zone.rule_type}]",
                (int(x), max(16, int(y) - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                color,
                1,
                cv2.LINE_AA,
            )
        output = cv2.addWeighted(overlay, self.zone_opacity, output, 1 - self.zone_opacity, 0)

        active_events = events_by_track or {}
        for tracked_object in tracked_objects:
            track_key = str(tracked_object.track_id)
            track_events = active_events.get(track_key, [])
            if any(ev.event_type in VIOLATION_TYPES for ev in track_events):
                color = self.event_color
            elif any(ev.event_type in WARNING_TYPES for ev in track_events) or track_events:
                color = self.warning_color
            else:
                color = self.normal_color
            x1, y1, x2, y2 = (int(value) for value in tracked_object.bbox)
            cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)
            label = (
                f"ID {tracked_object.track_id} {tracked_object.class_name} "
                f"{tracked_object.confidence:.2f}"
            )
            if track_events:
                event_text = ",".join(
                    f"{event.event_type}:{event.risk_level}" for event in track_events
                )
                label = f"{label} {event_text}"
            cv2.putText(
                output,
                label,
                (x1, max(16, y1 - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                color,
                1,
                cv2.LINE_AA,
            )
        return output
