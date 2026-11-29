"""Trace real video detections and the conditions blocking behavior rules."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
import json
from math import hypot
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ai-worker"))

from app.config.ai_config import load_ai_config
from app.config.behavior_config import camera_behavior_config, gathering_settings, presence_settings, roi_near_moto_settings
from app.events.gathering import Gathering
from app.events.long_presence import LongPresence
from app.events.person_near_moto import PersonNearMoto
from app.runtime import build_pipeline
from app.runtime_config import camera_zones
from app.video.source import MP4VideoSource


class DetectorTrace:
    def __init__(self, detector):
        self.detector = detector
        self.last = []

    def detect(self, frame):
        self.last = self.detector.detect(frame)
        return self.last


class TrackerTrace:
    def __init__(self, tracker):
        self.tracker = tracker
        self.last = []

    def update(self, *args):
        self.last = self.tracker.update(*args)
        return self.last

    def reset(self):
        self.tracker.reset()


class GatheringTrace(Gathering):
    stationary = ()

    def _stationary_people(self, *args):
        result = super()._stationary_people(*args)
        self.stationary = tuple(sorted(result))
        return result


class VisibleRuns:
    def __init__(self, gap):
        self.gap = gap
        self.previous = {}
        self.starts = {}
        self.longest = {}

    def observe(self, at, identifiers):
        current = set(identifiers)
        for identifier in current:
            if identifier not in self.previous or at - self.previous[identifier] > self.gap:
                self.starts[identifier] = at
            self.longest[identifier] = max(self.longest.get(identifier, 0), at - self.starts[identifier])
        self.previous = {identifier: at for identifier in current}


def rounded(value):
    return round(float(value), 4)


def video_trace(camera, snapshot, folder, config):
    identifier = camera["public_id"]
    behavior = camera_behavior_config(config / "behaviors.yaml", identifier, snapshot["overrides"])
    pipeline = build_pipeline(load_ai_config(config / "ai.yaml"), ROOT, recovery=behavior["tracking"])
    detector = pipeline.detector = DetectorTrace(pipeline.detector)
    tracker = pipeline.tracker = TrackerTrace(pipeline.tracker)
    presence = LongPresence(presence_settings(behavior)) if presence_settings(behavior).enabled else None
    group_settings = gathering_settings(behavior)
    group = GatheringTrace(group_settings) if group_settings.enabled else None
    near = {}
    if camera["name"].startswith("CAM 06"):
        from dataclasses import replace
        for roi in camera["rois"]:
            settings = roi_near_moto_settings(behavior, roi["public_id"], snapshot["overrides"])
            if settings.enabled:
                for ratio in (settings.distance_ratio, 0.10):
                    near[ratio] = PersonNearMoto(roi["public_id"], replace(settings, distance_ratio=ratio))
    start = datetime(2026, 11, 29, 12, tzinfo=UTC)
    name = camera["name"][:6].replace(" ", "")
    summary = {
        "camera": camera["name"], "source_uri": camera["source_uri"], "frames": 0,
        "person_detected_frames": 0, "person_tracked_frames": 0,
        "detected_three_person_frames": 0, "tracked_three_person_frames": 0,
        "stationary_three_person_frames": 0, "max_gathering_seconds": 0,
        "max_presence_seconds": 0, "presence_starts": 0, "gathering_starts": 0,
        "near": {}, "person_tracks": {},
    }
    track_counts = summary["person_tracks"]
    runs = {str(gap): VisibleRuns(gap) for gap in (1.0, 2.0)}
    three_runs = {str(gap): VisibleRuns(gap) for gap in (1.0, 2.0)}
    previous_person_ids = set()
    previous_at = None
    raw_last = {}
    raw_gaps = []
    zones = None
    last_size = None
    source = ROOT / "media" / camera["source_uri"]
    with MP4VideoSource(source) as video, (folder / f"{name}-frames.jsonl").open("x", encoding="utf-8") as output:
        while packet := video.read():
            at = packet.source_time_seconds
            height, width = packet.frame.shape[:2]
            size = width, height
            if size != last_size:
                zones = pipeline.zone_manager = camera_zones(camera["rois"], *size)
                last_size = size
            result = pipeline.process_frame(packet.frame, frame_number=packet.frame_number,
                                            observed_at=at, tracking_time_seconds=at)
            detections = detector.last
            tracks = result.state.observed_tracks
            people = [track for track in tracks if track.stable_class_name == "person"]
            bikes = [track for track in tracks if track.stable_class_name == "moto"]
            person_ids = {track.canonical_id for track in people}
            detection_people = [row for row in detections if row.class_name == "person"]
            summary["frames"] += 1
            summary["person_detected_frames"] += bool(detection_people)
            summary["person_tracked_frames"] += bool(people)
            summary["detected_three_person_frames"] += len(detection_people) >= 3
            summary["tracked_three_person_frames"] += len(people) >= 3
            for gap, observer in runs.items():
                observer.observe(at, person_ids)
                three_runs[gap].observe(at, ["three"] if len(people) >= 3 else [])
            for track in people:
                key = str(track.canonical_id)
                info = track_counts.setdefault(key, {
                    "first_at": rounded(at), "last_at": rounded(at), "frames": 0,
                    "consecutive_seconds": 0, "raw_ids": set(),
                })
                info["last_at"] = rounded(at)
                info["frames"] += 1
                info["raw_ids"].update(track.raw_track_ids)
                if track.canonical_id in previous_person_ids and previous_at is not None:
                    if at - previous_at <= behavior["timing"]["max_observation_gap_seconds"]:
                        info["consecutive_seconds"] += at - previous_at
            for raw in tracker.last:
                if raw.class_name != "person":
                    continue
                previous = raw_last.get(raw.track_id)
                if previous is not None and at - previous > 0.5:
                    raw_gaps.append({"raw_id": raw.track_id, "from": rounded(previous),
                                     "to": rounded(at), "seconds": rounded(at - previous)})
                raw_last[raw.track_id] = at
            record = {
                "frame": packet.frame_number, "at": rounded(at),
                "detections": [{"class": row.class_name, "confidence": rounded(row.confidence),
                                "bbox": [rounded(value) for value in row.bbox]} for row in detections],
                "raw_tracks": [{"id": row.track_id, "class": row.class_name, "bbox": [rounded(v) for v in row.bbox]}
                               for row in tracker.last],
                "tracks": [{"id": track.canonical_id, "class": track.stable_class_name,
                            "confidence": rounded(track.confidence), "bbox": [rounded(v) for v in track.bbox],
                            "foot": [rounded(v) for v in track.foot_point], "raw_ids": sorted(track.raw_track_ids)}
                           for track in tracks],
            }
            if presence:
                observed = presence.observe(at, tracks)
                summary["presence_starts"] += len(observed.started)
                current_durations = {str(key): rounded(value.duration_seconds) for key, value in presence._tracks.items()}
                summary["max_presence_seconds"] = max(summary["max_presence_seconds"], max(current_durations.values(), default=0))
                record["presence"] = current_durations
            if group:
                observed = group.observe(at, tracks, size)
                summary["gathering_starts"] += len(observed.started)
                durations = [value.duration for value in group._groups.values()]
                summary["max_gathering_seconds"] = max(summary["max_gathering_seconds"], max(durations, default=0))
                summary["stationary_three_person_frames"] += len(group.stationary) >= 3
                record["gathering"] = {
                    "stationary_ids": group.stationary,
                    "groups": [{"core_ids": sorted(entry.core_anchors), "seconds": rounded(entry.duration)}
                               for entry in group._groups.values()],
                    "pairwise_distances": [
                        {"ids": [left.canonical_id, right.canonical_id],
                         "ratio": rounded(hypot(left.foot_point[0] - right.foot_point[0],
                                               left.foot_point[1] - right.foot_point[1]) / hypot(*size))}
                        for index, left in enumerate(people) for right in people[index + 1:]
                    ],
                }
            for ratio, observer in near.items():
                observed = observer.observe(at, start + timedelta(seconds=at), tracks,
                                            zones.get(observer.roi_id), size)
                key = str(ratio)
                stats = summary["near"].setdefault(key, {
                    "starts": 0, "near_person_frames": 0, "ambiguous_person_frames": 0,
                    "unique_person_frames": 0, "unique_parked_frames": 0,
                    "max_contact_seconds": 0, "min_distance_ratio": None,
                })
                stats["starts"] += len(observed.started)
                contacts = []
                for person in people:
                    distances = [(bike.canonical_id, hypot(
                        person.foot_point[0] - bike.foot_point[0],
                        person.foot_point[1] - bike.foot_point[1]) / hypot(*size)) for bike in bikes]
                    if distances:
                        closest = min(distance for _, distance in distances)
                        existing = stats["min_distance_ratio"]
                        stats["min_distance_ratio"] = closest if existing is None else min(existing, closest)
                    candidates = [bike for bike, distance in distances if distance <= ratio]
                    stats["near_person_frames"] += bool(candidates)
                    stats["ambiguous_person_frames"] += len(candidates) > 1
                    stats["unique_person_frames"] += len(candidates) == 1
                    qualified = [bike for bike in candidates if bike in observer._vehicles
                                 and observer._vehicles[bike].still_seconds >= observer.settings.parked_seconds]
                    stats["unique_parked_frames"] += len(candidates) == 1 and bool(qualified)
                    contacts.append({"person": person.canonical_id,
                                     "distances": {str(bike): rounded(distance) for bike, distance in distances},
                                     "candidates": candidates, "parked_candidates": qualified})
                vehicles = [{"bike": bike, "still_seconds": rounded(entry.still_seconds),
                             "contacts": {str(person): rounded(contact.duration) for person, contact in entry.contacts.items()}}
                            for bike, entry in observer._vehicles.items()]
                stats["max_contact_seconds"] = max(stats["max_contact_seconds"], max(
                    (contact.duration for entry in observer._vehicles.values() for contact in entry.contacts.values()), default=0))
                record.setdefault("near_moto", {})[key] = {"people": contacts, "vehicles": vehicles}
            output.write(json.dumps(record, separators=(",", ":")) + "\n")
            previous_person_ids, previous_at = person_ids, at
    for key, value in track_counts.items():
        value["raw_ids"] = sorted(value["raw_ids"])
        value["consecutive_seconds"] = rounded(value["consecutive_seconds"])
        value["longest_visible_run_1s"] = rounded(runs["1.0"].longest.get(int(key), 0))
        value["longest_visible_run_2s"] = rounded(runs["2.0"].longest.get(int(key), 0))
    summary["three_people_max_run"] = {key: rounded(observer.longest.get("three", 0))
                                     for key, observer in three_runs.items()}
    summary["raw_gaps_over_0_5s"] = raw_gaps
    summary["seconds"] = previous_at
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8-sig"))
    results = {}
    for camera in snapshot["cameras"]:
        if camera["name"][:6] not in ("CAM 04", "CAM 06", "CAM 07", "CAM 08"):
            continue
        result = video_trace(camera, snapshot, args.output, ROOT / "config")
        results[camera["name"]] = result
        (args.output / "summary.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"camera": result["camera"], "frames": result["frames"],
                          "people_detected": result["person_detected_frames"],
                          "people_tracked": result["person_tracked_frames"],
                          "presence_seconds": result["max_presence_seconds"],
                          "group_seconds": result["max_gathering_seconds"], "near": result["near"]},
                         ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
