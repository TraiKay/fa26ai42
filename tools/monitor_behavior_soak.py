"""Drive the isolated Docker worker and record camera and resource samples."""

import json
import subprocess
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import urlopen

from redis import Redis


def command(*args):
    return subprocess.check_output(
        args, text=True, encoding="utf-8", errors="replace", timeout=45, stderr=subprocess.STDOUT
    ).strip()


def percentile(values, fraction):
    ordered = sorted(values)
    return round(ordered[min(int(len(ordered) * fraction), len(ordered) - 1)], 2) if ordered else None


def summarize(samples, cameras):
    summary = {}
    for camera in cameras:
        camera_id = camera["public_id"]
        reads = [frame for item in samples for frame in item["frames"] if frame["camera_id"] == camera_id]
        usable = [row for row in reads if row["age_ms"] is not None]
        ages = [row["age_ms"] for row in usable]
        summary[camera["name"]] = {
            "samples": len(reads),
            "available": len(usable),
            "older_than_2s": sum(age > 2000 for age in ages),
            "age_p50_ms": percentile(ages, 0.5),
            "age_p95_ms": percentile(ages, 0.95),
            "age_max_ms": round(max(ages), 2) if ages else None,
            "sessions_observed": len({row["session"] for row in usable}),
            "distinct_frames_observed": len({(row["session"], row["sequence"]) for row in usable}),
        }
    return summary


def frame_sample(camera, raw, observed_at):
    result = {"camera_id": camera["public_id"], "age_ms": None}
    if raw is not None:
        row = json.loads(raw)
        assert row["camera_id"] == camera["public_id"] and row["schema_version"] == "2.0.0"
        age_ms = (observed_at - datetime.fromisoformat(row["captured_at"])).total_seconds() * 1000
        result.update(age_ms=round(age_ms, 2), session=row["camera_session_id"], sequence=row["frame_sequence"],
                      signals=Counter(signal["kind"] for signal in row["behaviors"]))
    return result


def measure(redis, manifest, output, phase, count, seconds):
    cameras = manifest["cameras"][:count]
    redis.set(manifest["config_key"], json.dumps({"cameras": cameras, "overrides": manifest["overrides"]}))
    prefix = manifest["live_prefix"] + "-v2:"
    keys = [prefix + camera["public_id"] for camera in cameras]
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        if all(redis.mget(keys)):
            break
        time.sleep(2)
    else:
        raise TimeoutError(f"{phase}: all {count} cameras did not publish within 120 seconds")
    time.sleep(manifest["warmup_seconds"])
    print(f"{phase}: measuring {count} cameras for {seconds} seconds", flush=True)
    start = time.monotonic()
    samples = []
    with (output / f"{phase}-samples.jsonl").open("x", encoding="utf-8", buffering=1) as log:
        while (elapsed := time.monotonic() - start) < seconds:
            with redis.pipeline(transaction=False) as query:
                raw_frames, (epoch, micros) = query.mget(keys).time().execute()
            observed_at = datetime.fromtimestamp(epoch, UTC).replace(microsecond=micros)
            windows_at = datetime.now(UTC)
            frames = [
                frame_sample(camera, raw, observed_at)
                for camera, raw in zip(cameras, raw_frames, strict=True)
            ]
            gpu = command("nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits")
            stats = command("docker", "stats", "--no-stream", "--format", "{{json .}}", manifest["container"])
            try:
                with urlopen("http://127.0.0.1:18082/health", timeout=4) as response:
                    production_health = response.status
            except OSError:
                production_health = None
            item = {"elapsed_seconds": round(elapsed, 2), "utc": observed_at.isoformat(),
                    "clock_basis": "redis_server",
                    "windows_minus_redis_ms": round((windows_at - observed_at).total_seconds() * 1000, 2),
                    "frames": frames, "gpu_system": gpu, "container": json.loads(stats), "main_http_health": production_health}
            samples.append(item)
            log.write(json.dumps(item) + "\n")
            if len(samples) == 1 or len(samples) % 12 == 0:
                print(f"{phase}: {elapsed:.0f}/{seconds}s, {sum(row['age_ms'] is not None for row in frames)}/{count} images", flush=True)
            time.sleep(max(0, 5 - (time.monotonic() - start - elapsed)))
    result = {"duration_seconds": round(time.monotonic() - start, 2), "sample_count": len(samples),
              "cameras": summarize(samples, cameras)}
    (output / f"{phase}-summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main():
    manifest_path = Path(sys.argv[1]).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    output = manifest_path.parent
    run = manifest["run"]
    if len(run) != 32 or manifest["container"] != f"behavior-soak-{run}" or manifest["redis_db"] != 14:
        raise ValueError("Use a manifest generated for the isolated soak test")
    label = command("docker", "inspect", "--format", '{{index .Config.Labels "fa26ai42.test"}}', manifest["container"])
    if label != "behavior-step6":
        raise ValueError("Expected test container label")
    results = {}
    with Redis(host="127.0.0.1", port=56379, db=14, decode_responses=True, socket_timeout=5) as redis:
        try:
            redis.ping()
            results["four"] = measure(redis, manifest, output, "four", 4, manifest["four_seconds"])
            results["eight"] = measure(redis, manifest, output, "eight", 8, manifest["eight_seconds"])
        finally:
            command("docker", "stop", "--time", "18", manifest["container"])
            (output / "worker-timestamped.log").write_text(
                command("docker", "logs", "--timestamps", manifest["container"]) + "\n", encoding="utf-8"
            )
            for suffix, name in (("", "security-events.jsonl"), (":behavior-transition", "behavior-events.jsonl")):
                with (output / name).open("x", encoding="utf-8") as file:
                    for _, fields in redis.xrange(manifest["event_key"] + suffix):
                        file.write(fields["payload"] + "\n")
    (output / "result.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Completed soak: {output}", flush=True)


if __name__ == "__main__":
    main()
