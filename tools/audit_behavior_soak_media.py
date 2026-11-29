"""Verify media referenced by the isolated soak run inside the worker image."""

import json
import subprocess
from pathlib import Path
from uuid import UUID

import cv2


def evidence_paths(log):
    artifacts = {}
    with log.open(encoding="utf-8-sig") as rows:
        for line in rows:
            if not line.strip():
                continue
            payload = json.loads(line)
            identifier = str(UUID(payload["occurrence_id"]))
            for field, name in (("snapshot_path", "snapshot.jpg"), ("clip_path", "clip.mp4")):
                if (path := payload["media"][field]) is None:
                    continue
                if path != f"behaviors/{identifier}/{name}":
                    raise ValueError("Evidence path does not belong to the recorded occurrence")
                artifacts[path] = payload["kind"]
    return artifacts


def inspect_clip(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "format=duration:stream=codec_name,pix_fmt", "-of", "json", str(path)],
        capture_output=True, check=True, text=True, timeout=10,
    )
    video = json.loads(result.stdout)
    duration = float(video["format"]["duration"])
    stream, = video["streams"]
    if stream != {"codec_name": "h264", "pix_fmt": "yuv420p"} or not 0 < duration <= 15:
        raise ValueError(f"Unexpected behavior clip encoding or duration: {path.name}")
    return duration


def main():
    root = Path("/workspace/media")
    artifacts = evidence_paths(Path("/results/behavior-events.jsonl"))
    durations = []
    snapshots = 0
    for path in artifacts:
        absolute = (root / path).resolve()
        if not absolute.is_relative_to(root) or not absolute.is_file():
            raise FileNotFoundError(path)
        if absolute.suffix == ".jpg":
            image = cv2.imread(str(absolute))
            if image is None or image.shape[:2] != (360, 640):
                raise ValueError(f"Invalid full-frame JPEG: {path}")
            snapshots += 1
        else:
            durations.append(inspect_clip(absolute))
    print(json.dumps({
        "snapshot_count": snapshots,
        "clip_count": len(durations),
        "clip_seconds_min": min(durations, default=None),
        "clip_seconds_max": max(durations, default=None),
        "codec": "h264/yuv420p" if durations else None,
        "kinds_with_media": sorted(set(artifacts.values())),
    }))


if __name__ == "__main__":
    main()
