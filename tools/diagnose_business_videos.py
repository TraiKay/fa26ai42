"""Replay the business test files against the stored preview camera configuration."""

from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from importlib import util
import json
from pathlib import Path
from math import hypot
from statistics import median, quantiles
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ai-worker"))

from app.config.ai_config import load_ai_config
from app.config.behavior_config import camera_behavior_config, gathering_settings, presence_settings, roi_near_moto_settings
from app.config.events_config import load_events_config
from app.events.gathering import Gathering
from app.events.long_presence import LongPresence
from app.events.person_near_moto import PersonNearMoto
from app.events.pipeline_adapter import event_frame_from_pipeline
from app.events.security_event_engine import SecurityEventEngine
from app.runtime import build_pipeline
from app.runtime_config import camera_zones
from app.video.source import MP4VideoSource


def baseline_manager(path):
    spec = util.spec_from_file_location("baseline_track_state", path)
    module = util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.TrackStateManager


class CompareIdentity:
    def __init__(self, current, previous_type):
        self.current = current
        settings = {name: getattr(current, name) for name in (
            "class_names", "class_groups", "class_vote_window", "id_recovery_window_frames",
            "id_recovery_iou_threshold", "id_recovery_distance_pixels", "person_moto_rules",
            "recovery_seconds", "recovery_distance_ratio",
        )}
        self.previous = previous_type(**settings)
        self.last = {}
        self.short_changes = [0, 0]
        self.long_gaps = 0

    def observe_frame(self, observations, **context):
        previous = self.previous.observe_frame(observations, **context)
        current = self.current.observe_frame(observations, **context)
        timestamp = context["observed_at"]
        for raw, old, new in zip(observations, previous.observed_tracks, current.observed_tracks, strict=True):
            old_id, new_id = old.canonical_id, new.canonical_id
            last = self.last.get(raw.raw_track_id)
            if last:
                gap = timestamp - last[0]
                if gap <= self.current.recovery_seconds:
                    self.short_changes[0] += old_id != last[1]
                    self.short_changes[1] += new_id != last[2]
                else:
                    self.long_gaps += 1
            self.last[raw.raw_track_id] = (timestamp, old_id, new_id)
        return current


def replay(pipeline, camera, behavior, overrides, events_config, *, trial=False):
    camera_id = camera["public_id"]
    start = datetime(2026, 11, 29, 12, tzinfo=UTC)
    zones_by_size = {}
    intervals = []
    previous_at = None
    presence_config = presence_settings(behavior)
    group_config = gathering_settings(behavior)
    presence = LongPresence(presence_config) if presence_config.enabled else None
    group = Gathering(group_config) if group_config.enabled else None
    near = {}
    for roi in camera["rois"]:
        roi_id = roi["public_id"]
        settings = roi_near_moto_settings(behavior, roi_id, overrides)
        if settings.enabled and roi["enabled"]:
            near[roi_id] = PersonNearMoto(roi_id, settings)
    engine = SecurityEventEngine(events_config)
    intrusion_trial = SecurityEventEngine(replace(events_config, timing=replace(
        events_config.timing, debounce_seconds=0.5))) if trial and camera["name"].startswith("CAM 01") else None
    near_trials = {(roi_id, ratio): PersonNearMoto(roi_id, replace(engine.settings, distance_ratio=ratio))
                   for roi_id, engine in near.items() for ratio in (0.06, 0.08, 0.10)} if trial else {}
    trial_starts = {f"{ratio:.2f}": 0 for _, ratio in near_trials}
    trial_contacts = dict.fromkeys(trial_starts, 0.0)
    min_distance_ratio = None
    trio_since = None
    max_trio_seconds = 0.0
    roi_seen = {}
    totals = dict(roi_starts=0, presence_starts=0, near_starts=0, gathering_starts=0,
                  max_roi_continuous_seconds=0, max_presence_seconds=0, max_bike_still_seconds=0,
                  max_near_contact_seconds=0, max_person_count=0, max_group_seconds=0)
    source = ROOT / "media" / camera["source_uri"]
    with MP4VideoSource(source) as video:
        while packet := video.read():
            at = packet.source_time_seconds
            if previous_at is not None:
                intervals.append(at - previous_at)
            previous_at = at
            height, width = packet.frame.shape[:2]
            size = (width, height)
            if size not in zones_by_size:
                zones_by_size[size] = camera_zones(camera["rois"], *size)
            pipeline.zone_manager = zones_by_size[size]
            result = pipeline.process_frame(packet.frame, frame_number=packet.frame_number,
                                            observed_at=at, tracking_time_seconds=at)
            tracks = result.state.observed_tracks
            frame = event_frame_from_pipeline(camera_id=camera_id, camera_session_id=camera_id,
                                              source_timestamp_utc=start.timestamp() + at, pipeline_result=result,
                                              zone_manager=pipeline.zone_manager)
            transitions = engine.process_frame(frame)
            totals["roi_starts"] += sum(item.payload["lifecycle"] == "start" for item in transitions)
            if intrusion_trial:
                candidate_starts = sum(item.payload["lifecycle"] == "start"
                                       for item in intrusion_trial.process_frame(frame))
                totals["intrusion_debounce_0_5_starts"] = totals.get("intrusion_debounce_0_5_starts", 0) + candidate_starts
            roi_seen = {item.canonical_track_id: roi_seen.get(item.canonical_track_id, at)
                        for item in frame.observations if item.group in item.zone.groups_watched}
            totals["max_roi_continuous_seconds"] = max(totals["max_roi_continuous_seconds"],
                                                       max((at - value for value in roi_seen.values()), default=0))
            people = [track for track in tracks if track.stable_class_name == "person"]
            totals["max_person_count"] = max(totals["max_person_count"], len(people))
            if presence:
                totals["presence_starts"] += len(presence.observe(at, tracks).started)
                totals["max_presence_seconds"] = max(totals["max_presence_seconds"], max(
                    (entry.duration_seconds for entry in presence._tracks.values()), default=0))
            if group:
                totals["gathering_starts"] += len(group.observe(at, tracks, size).started)
                totals["max_group_seconds"] = max(totals["max_group_seconds"], max(
                    (entry.duration for entry in group._groups.values()), default=0))
                if len(people) < 3:
                    trio_since = None
                else:
                    if trio_since is None or (intervals and intervals[-1] > group.settings.max_observation_gap_seconds):
                        trio_since = at
                    max_trio_seconds = max(max_trio_seconds, at - trio_since)
            for roi_id, observer in near.items():
                outcome = observer.observe(at, start + timedelta(seconds=at), tracks,
                                           pipeline.zone_manager.get(roi_id), size)
                totals["near_starts"] += len(outcome.started)
                totals["max_bike_still_seconds"] = max(totals["max_bike_still_seconds"], max(
                    (entry.still_seconds for entry in observer._vehicles.values()), default=0))
                totals["max_near_contact_seconds"] = max(totals["max_near_contact_seconds"], max(
                    (contact.duration for entry in observer._vehicles.values() for contact in entry.contacts.values()), default=0))
            for (roi_id, ratio), observer in near_trials.items():
                result = observer.observe(at, start + timedelta(seconds=at), tracks,
                                          pipeline.zone_manager.get(roi_id), size)
                label = f"{ratio:.2f}"
                trial_starts[label] += len(result.started)
                trial_contacts[label] = max(trial_contacts[label], max(
                    (contact.duration for entry in observer._vehicles.values() for contact in entry.contacts.values()), default=0))
            if near_trials:
                distances = [hypot(person.foot_point[0] - vehicle.foot_point[0],
                                   person.foot_point[1] - vehicle.foot_point[1]) / hypot(*size)
                             for person in people for vehicle in tracks if vehicle.stable_class_name == "moto"]
                if distances:
                    min_distance_ratio = min(min(distances), min_distance_ratio) if min_distance_ratio is not None else min(distances)
    positive = [value for value in intervals if value > 0]
    totals.update(frames=1 + len(intervals), seconds=previous_at,
                  frame_interval_median_ms=median(positive) * 1000,
                  frame_interval_p95_ms=quantiles(positive, n=20)[-1] * 1000,
                  same_raw_short_gap_changes=pipeline.state_manager.short_changes,
                  same_raw_long_gaps=pipeline.state_manager.long_gaps)
    if group:
        totals["max_three_people_visible_seconds"] = max_trio_seconds
    if near_trials:
        totals["near_trial_starts_by_distance"] = trial_starts
        totals["near_trial_contact_seconds_by_distance"] = {key: round(value, 3) for key, value in trial_contacts.items()}
        totals["min_person_to_bike_distance_ratio"] = min_distance_ratio
    return {key: round(value, 3) if isinstance(value, float) else value for key, value in totals.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--camera", nargs="+", type=int, choices=range(1, 9))
    parser.add_argument("--trial", action="store_true")
    parser.add_argument("--recovery-seconds", type=float, choices=(1.5, 2.0))
    args = parser.parse_args()
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8-sig"))
    config = ROOT / "config"
    ai = load_ai_config(config / "ai.yaml")
    events = load_events_config(config / "events.yaml")
    baseline = baseline_manager(ROOT / "infra/.runtime/behavior-release/eb0b7e71ed/worker-app/tracking/track_state_manager.py")
    result = {}
    for index, camera in enumerate(snapshot["cameras"], start=1):
        if args.camera and index not in args.camera:
            continue
        camera_id = camera["public_id"]
        behavior = camera_behavior_config(config / "behaviors.yaml", camera_id, snapshot["overrides"])
        if args.recovery_seconds is not None:
            behavior["tracking"]["recovery_seconds"] = args.recovery_seconds
        current = build_pipeline(ai, ROOT, recovery=behavior["tracking"])
        current.state_manager = CompareIdentity(current.state_manager, baseline)
        result[camera["name"]] = replay(current, camera, behavior, snapshot["overrides"], events, trial=args.trial)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(camera["name"], result[camera["name"]], flush=True)


if __name__ == "__main__":
    main()
