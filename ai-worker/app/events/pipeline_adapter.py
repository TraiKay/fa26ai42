"""Adapter from AI pipeline observations to event-engine input."""

from __future__ import annotations

from app.events.security_event_engine import EventFrame, EventObservation
from app.pipeline import PipelineFrameResult
from app.zones.zone_manager import ZoneManager


def event_frame_from_pipeline(
    *,
    camera_id: str,
    camera_session_id: str,
    source_timestamp_utc: float,
    pipeline_result: PipelineFrameResult,
    zone_manager: ZoneManager,
) -> EventFrame:
    """Build event observations without exposing raw frames to rule logic."""

    if not camera_session_id:
        raise ValueError("camera_session_id cannot be empty")
    tracks = {
        track.canonical_id: track
        for track in pipeline_result.state.tracks
    }
    observations: list[EventObservation] = []
    for match in pipeline_result.roi_matches:
        try:
            base_track = tracks[match.entity.canonical_id]
        except KeyError as error:
            raise ValueError(
                "semantic entity canonical_id has no base track snapshot"
            ) from error
        for zone_id in match.zone_ids:
            zone = zone_manager.get(zone_id)
            if zone is None:
                raise ValueError(f"pipeline referenced unknown zone: {zone_id}")
            observations.append(
                EventObservation(
                    zone=zone,
                    canonical_track_id=(
                        f"{camera_session_id}:{match.entity.canonical_id}"
                    ),
                    class_id=base_track.stable_class_id,
                    class_name=base_track.stable_class_name,
                    group=match.entity.group,
                    confidence=base_track.confidence,
                    bbox=base_track.bbox,
                    foot_point=base_track.foot_point,
                    semantic_class=match.entity.semantic_class,
                )
            )
    return EventFrame(
        camera_id=camera_id,
        observed_at=source_timestamp_utc,
        observations=tuple(observations),
    )
