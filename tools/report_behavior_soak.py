"""Summarize recorded system measurements and validate worker payloads."""

import argparse
import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from jsonschema import Draft202012Validator

from fa26ai42_backend.behavior_contract import BehaviorTransition


def read_lines(path):
    with path.open(encoding="utf-8-sig") as file:
        return [json.loads(line) for line in file if line.strip()]


def memory_mib(value):
    value = value.split(" / ", 1)[0]
    for suffix, multiplier in (("GiB", 1024), ("MiB", 1), ("KiB", 1 / 1024), ("B", 1 / 1024**2)):
        if value.endswith(suffix):
            return float(value[: -len(suffix)]) * multiplier
    raise ValueError(f"Unexpected Docker memory value: {value}")


def quick_stats(values):
    if not values:
        return None
    ordered = sorted(values)
    return {
        "min": round(ordered[0], 2),
        "median": round(statistics.median(ordered), 2),
        "p95": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))], 2),
        "max": round(ordered[-1], 2),
    }


def frame_rates(path):
    with path.open(encoding="utf-8-sig") as file:
        for line in file:
            stamp, separator, body = line.partition(" ")
            if separator and body.startswith('{"event": "frame_rates"'):
                yield datetime.fromisoformat(stamp), json.loads(body)


def accumulated_delay_ms(rate):
    count = rate["processed_frames"] - 1
    source_count = count + rate["skipped_frames"]
    processing_elapsed = count / rate["processed_fps"]
    video_elapsed = source_count / rate["source_fps"]
    return (processing_elapsed - video_elapsed) * 1000


def phase_metrics(samples, rates, cameras):
    first = datetime.fromisoformat(samples[0]["utc"])
    last = datetime.fromisoformat(samples[-1]["utc"])
    ages = [frame["age_ms"] for row in samples for frame in row["frames"] if frame["age_ms"] is not None]
    interval = [b["elapsed_seconds"] - a["elapsed_seconds"] for a, b in zip(samples, samples[1:])]
    fps = defaultdict(list)
    for stamp, rate in rates:
        if first <= stamp <= last and rate["processed_fps"] is not None:
            fps[rate["camera_id"]].append(rate)
    gpu = [tuple(map(int, row["gpu_system"].split(","))) for row in samples]
    return {
        "age_ms_all": quick_stats(ages),
        "negative_frame_age_count": sum(age < 0 for age in ages),
        "clock_basis": samples[0].get("clock_basis", "windows_host"),
        "windows_minus_redis_ms": quick_stats([
            row["windows_minus_redis_ms"] for row in samples if "windows_minus_redis_ms" in row
        ]),
        "docker_cpu_pct": quick_stats([float(row["container"]["CPUPerc"].rstrip("%")) for row in samples]),
        "docker_ram_mib": quick_stats([memory_mib(row["container"]["MemUsage"]) for row in samples]),
        "system_gpu_pct": quick_stats([usage for usage, _, _ in gpu]),
        "system_vram_mib": quick_stats([memory_used for _, memory_used, _ in gpu]),
        "max_sample_gap_seconds": round(max(interval, default=0), 2),
        "observed_wall_seconds": round(last.timestamp() - first.timestamp(), 2),
        "http_18082": Counter(str(row["main_http_health"]) for row in samples),
        "camera_fps": {
            camera["name"]: {
                "samples": len(fps[camera["public_id"]]),
                "source_fps": quick_stats([r["source_fps"] for r in fps[camera["public_id"]] if r["source_fps"] is not None]),
                "processed_fps": quick_stats([r["processed_fps"] for r in fps[camera["public_id"]]]),
                "added_playback_delay_ms": quick_stats([
                    accumulated_delay_ms(r) for r in fps[camera["public_id"]]
                    if r["source_fps"] and r["processed_fps"]
                ]),
                "max_reported_skipped_in_session": max(
                    (r["skipped_frames"] for r in fps[camera["public_id"]]), default=None
                ),
                "max_processing_delay_ms": max(
                    (r["max_processing_delay_ms"] for r in fps[camera["public_id"]]
                     if "max_processing_delay_ms" in r), default=None
                ),
            } for camera in cameras
        },
    }


def validate_messages(folder, contract):
    event_rows = read_lines(folder / "security-events.jsonl")
    check_security = Draft202012Validator(json.loads(contract.read_text(encoding="utf-8")))
    for event in event_rows:
        check_security.validate(event)
    occurrences = {}
    behavior_rows = read_lines(folder / "behavior-events.jsonl")
    for raw in behavior_rows:
        payload = BehaviorTransition.model_validate(raw)
        key = payload.occurrence_id
        if key in occurrences:
            previous = occurrences[key]
            assert previous.lifecycle != "end" and payload.sequence == previous.sequence + 1
            assert payload.camera_id == previous.camera_id and payload.camera_session_id == previous.camera_session_id
        else:
            assert payload.lifecycle == "start"
        occurrences[key] = payload
    return {
        "security_messages": len(event_rows),
        "security_event_types": Counter(event["event_type"] for event in event_rows if event["lifecycle"] == "start"),
        "behavior_messages": len(behavior_rows),
        "behavior_occurrences": Counter(row.kind for row in occurrences.values()),
        "behavior_lifecycle": Counter(row.lifecycle for row in occurrences.values()),
        "behavior_snapshots": sum(row.media.snapshot_path is not None for row in occurrences.values()),
        "behavior_clips": sum(row.media.clip_path is not None for row in occurrences.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--report-name", default="assessment.json")
    args = parser.parse_args()
    if Path(args.report_name).name != args.report_name or not args.report_name.endswith(".json"):
        parser.error("The report name must be a JSON filename")
    folder = args.folder.resolve()
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8-sig"))
    result = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    rates = list(frame_rates(folder / "worker-timestamped.log"))
    contract = Path(__file__).resolve().parents[1] / "docs/contracts/event-schema-v1.json"
    for phase, count in (("four", 4), ("eight", 8)):
        result[phase]["metrics"] = phase_metrics(
            read_lines(folder / f"{phase}-samples.jsonl"), rates, manifest["cameras"][:count]
        )
    result["payloads"] = validate_messages(folder, contract)
    output = folder / args.report_name
    with output.open("x", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(f"Assessment: {output}")


if __name__ == "__main__":
    main()
