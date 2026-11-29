"""Validate near-moto and gathering with controlled MP4 files and an untouched sample."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from math import cos, pi
import os
from pathlib import Path
import socket
import subprocess
import time
from urllib.request import Request, urlopen
from uuid import uuid4

import cv2

from rehearse_behavior_release import ROOT, docker, output, request, require, source_state


PARENT = ROOT / "infra/.runtime/behavior-rule-check"
DAY = timezone(timedelta(hours=7))
FPS = 4
SAMPLES = ROOT / "media/simulation-business"
FOOT_ROI = [[0.184, 0.451], [0.255, 0.451], [0.255, 0.519], [0.184, 0.519]]
FULL_ROI = [[0, 0], [1, 0], [1, 1], [0, 1]]


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def static_sample():
    source = next((ROOT / "media/samples").glob("*6AM*.mp4"))
    capture = cv2.VideoCapture(str(source))
    try:
        ok, image = capture.read()
        require(ok, "The original near-moto frame is unavailable")
        return image
    finally:
        capture.release()


def build_clip(path, image, seconds, *, moving=False):
    height, width = image.shape[:2]
    # Preserve the original fixture pixels so compression does not change the positive control.
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-n", "-f", "rawvideo",
            "-pixel_format", "bgr24", "-video_size", f"{width}x{height}", "-framerate", str(FPS),
            "-i", "pipe:0", "-an", "-c:v", "libx264rgb", "-threads", "2", "-crf", "0", str(path)]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as encoder:
        if moving:
            for index in range(seconds * FPS):
                offset = 100 * (1 - cos(2 * pi * index / (6 * FPS)))
                matrix = cv2.getRotationMatrix2D((0, 0), 0, 1)
                matrix[0, 2] = offset
                encoder.stdin.write(cv2.warpAffine(image, matrix, (width, height)).tobytes())
        else:
            frame = image.tobytes()
            for _ in range(seconds * FPS):
                encoder.stdin.write(frame)
        encoder.stdin.close()
        require(encoder.wait() == 0, "Test video encoding failed")


def update_config(origin, token, scope, identifier, content):
    request(origin, "/config-revisions", token=token, method="POST", status=201, body={
        "scope": scope, "scope_public_id": identifier, "expected_revision": 0, "config_version": "2.1.0",
        "config": {"behaviors": content},
    })


def window(center):
    return {"days": list(range(1, 8)),
            "start": (center - timedelta(hours=2)).strftime("%H:%M"),
            "end": (center + timedelta(hours=2)).strftime("%H:%M")}


def create_roi(origin, token, identifier, polygon):
    return request(origin, f"/cameras/{identifier}/rois", token=token, method="POST", status=201, body={
        "name": "Bãi giữ xe thử", "rule_type": "intrusion", "enabled": True,
        "coordinate_space": {"mode": "normalized", "width": 1, "height": 1}, "polygon": polygon,
        "groups_watched": ["people"], "groups_forbidden": [], "rule_parameters": {},
    })["public_id"]


def live_frame(origin, camera, token):
    url = f"{origin}/api/v1/cameras/{camera}/live-frame-v2"
    with urlopen(Request(url, headers={"Authorization": f"Bearer {token}"}), timeout=10) as response:
        return json.load(response) if response.status == 200 else None


def media(origin, identifier, kind, token):
    headers = {"Authorization": f"Bearer {token}"}
    if kind == "clip":
        headers["Range"] = "bytes=0-1023"
    path = f"{origin}/api/v1/behavior-occurrences/{identifier}/media/{kind}"
    with urlopen(Request(path, headers=headers), timeout=10) as response:
        content = response.read()
        if kind == "clip":
            require(response.status == 206 and len(content) == 1024, "Clip Range did not work")
        else:
            require(response.status == 200 and content[:2] == b"\xff\xd8" and content[-2:] == b"\xff\xd9",
                    "Behavior snapshot is invalid")
        return response.status


def collect(origin, token, cases):
    observed = {name: {"last_sequence": -1, "people_samples": 0, "near_scene_samples": 0,
                       "motion_samples": [], "signals": {}}
                for name in cases}
    deadline = time.monotonic() + 125
    while time.monotonic() < deadline:
        for name, case in cases.items():
            frame = live_frame(origin, case["camera_id"], token)
            state = observed[name]
            if not frame or frame["frame_sequence"] == state["last_sequence"]:
                continue
            state["last_sequence"] = frame["frame_sequence"]
            objects = frame["objects"]
            people = [item for item in objects if item["class_name"] == "person"]
            classes = {item["class_name"] for item in objects}
            if {"person", "moto"} <= classes or any(item["semantic_class"] == "person_moto" for item in objects):
                state["near_scene_samples"] += 1
            if len(people) >= 3:
                state["people_samples"] += 1
                state["motion_samples"].append(sum(item["bbox"]["x1"] for item in people) / len(people))
            for signal in frame["behaviors"]:
                if signal["kind"] in ("person_near_moto", "gathering"):
                    state["signals"].setdefault(signal["occurrence_id"], signal)
        if all(observed[name]["last_sequence"] >= case["minimum_sequence"] for name, case in cases.items()):
            break
        time.sleep(0.4)
    return observed


def main():
    source_before = source_state()
    release = Path((ROOT / "infra/.runtime/behavior-release/prepared.txt").read_text(encoding="utf-8").strip())
    manifest = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    run = uuid4().hex[:10]
    folder = PARENT / run
    videos = folder / "videos"
    videos.mkdir(parents=True, exist_ok=False)
    print(f"Test artifacts: {folder}", flush=True)
    fixture = cv2.imread(str(ROOT / "ai-worker/.runtime/gathering-step4/final-3886bcc8/fixture.png"))
    require(fixture is not None, "The three-person fixture is unavailable")
    build_clip(videos / "near.mp4", static_sample(), 16)
    build_clip(videos / "still.mp4", fixture, 43)
    build_clip(videos / "moving.mp4", fixture, 43, moving=True)
    source_video = max(SAMPLES.glob("*.mp4"), key=lambda path: path.stat().st_size)
    print(f"PASS prepared controlled inputs; original sample {source_video.name}", flush=True)

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    project = f"fa26ai42-rule-check-{run}"
    settings = {
        "WEB_PORT": str(port), "DATABASE_PASSWORD": uuid4().hex, "JWT_SECRET": uuid4().hex + uuid4().hex,
        "BOOTSTRAP_ADMIN_USERNAME": "behavior-rule-check", "BOOTSTRAP_ADMIN_PASSWORD": uuid4().hex,
    }
    # Use the already deployed release, replacing only the input mount and replay loop on this project.
    override = folder / "fixtures.yaml"
    override.write_text(f"""services:
  ai-worker:
    environment:
      SIMULATE_VIDEO_LOOP: "0"
    volumes:
      - ./{videos.relative_to(ROOT).as_posix()}:/workspace/media/rule-fixtures:ro
""", encoding="utf-8")
    env_file = folder / "test-private.env"
    env_file.write_text("".join(f"{key}={value}\n" for key, value in settings.items()), encoding="ascii")
    compose = ("compose", "--project-directory", ROOT, "--env-file", env_file, "-p", project,
               "-f", ROOT / "compose.yaml", "-f", ROOT / "infra/preview-camera-wall.yaml",
               "-f", release / "overlay-candidate.yaml", "-f", override)

    def run_compose(*args):
        return output(docker(*compose, *args, env={**os.environ, **settings}), "Isolated rule check")

    flags = ("--no-build", "--pull", "never")
    run_compose("up", "-d", *flags, "--wait", "--wait-timeout", "120", "frontend", "event-consumer", "config-exporter")
    token = request(origin, "/auth/token", method="POST", body={
        "username": settings["BOOTSTRAP_ADMIN_USERNAME"], "password": settings["BOOTSTRAP_ADMIN_PASSWORD"],
    })["access_token"]
    defaults = request(origin, "/config-revisions/behaviors?scope=global", token=token)["effective_config"]
    require(not defaults["near_moto"]["enabled"] and not defaults["gathering"]["enabled"], "Unexpected default rules")
    update_config(origin, token, "global", None, {"presence": {"enabled": False}})
    now = datetime.now(DAY)
    active_window, closed_window = window(now), window(now + timedelta(hours=12))
    inputs = (
        ("near-open", "Gần xe · Trong lịch", "rule-fixtures/near.mp4", 59),
        ("near-closed", "Gần xe · Ngoài lịch", "rule-fixtures/near.mp4", 59),
        ("group-still", "Tụ tập · Đứng tại chỗ", "rule-fixtures/still.mp4", 165),
        ("group-moving", "Tụ tập · Di chuyển", "rule-fixtures/moving.mp4", 165),
        ("group-disabled", "Tụ tập · Tắt theo camera", "rule-fixtures/still.mp4", 165),
    )
    cases = {}
    for key, name, source, minimum in (*inputs, ("original", "MP4 gốc", f"simulation-business/{source_video.name}", 10)):
        camera = request(origin, "/cameras", token=token, method="POST", status=201, body={
            "name": name, "source_type": "file", "source_uri": source, "enabled": True,
        })["public_id"]
        case = cases[key] = {"camera_id": camera, "minimum_sequence": minimum}
        if key.startswith("near-") or key == "original":
            case["roi_id"] = roi = create_roi(origin, token, camera, FULL_ROI if key == "original" else FOOT_ROI)
            update_config(origin, token, "roi", roi, {"near_moto": {
                "enabled": True, "schedules": [closed_window if key == "near-closed" else active_window],
            }})
            saved = request(origin, f"/config-revisions/behaviors?scope=roi&scope_public_id={roi}", token=token)
            require(saved["effective_config"]["near_moto"]["enabled"], "ROI rule was not saved")
        if key in ("group-still", "group-moving", "original"):
            update_config(origin, token, "camera", camera, {"gathering": {"enabled": True}})
            saved = request(origin, f"/config-revisions/behaviors?scope=camera&scope_public_id={camera}", token=token)
            require(saved["effective_config"]["gathering"]["enabled"], "Camera rule was not saved")

    write_json(folder / "preview.json", {"run": run, "project": project, "origin": origin, "cases": cases})
    run_compose("up", "-d", *flags, "ai-worker")
    observed = collect(origin, token, cases)
    write_json(folder / "live.json", observed)
    # EOF closes the occurrences and flushes evidence shortly after the final inference.
    deadline = time.monotonic() + 35
    history = {}
    while time.monotonic() < deadline:
        for key, case in cases.items():
            history[key] = request(origin, f"/behavior-occurrences?camera_id={case['camera_id']}", token=token)["items"]
        if all(any(row["status"] == "ended" and row["has_snapshot"] and row["has_clip"]
                   for row in history[key]) for key in ("near-open", "group-still")):
            break
        time.sleep(0.5)
    write_json(folder / "history.json", history)
    for key, case in cases.items():
        require(observed[key]["last_sequence"] >= case["minimum_sequence"], f"Incomplete video processing: {key}")
    for key in ("near-closed", "group-moving", "group-disabled"):
        require(not history[key] and not observed[key]["signals"], f"Unexpected occurrence: {key}")
    movement = observed["group-moving"]["motion_samples"]
    require(len(movement) >= 10 and max(movement) - min(movement) >= 50,
            "Moving control did not keep three tracked people across the movement")
    require(observed["group-disabled"]["people_samples"] >= 10, "Disabled control lost the group")
    require(observed["near-closed"]["near_scene_samples"] >= 10, "Closed schedule control lost people or motorbikes")

    proofs = {}
    for key, kind, threshold in (("near-open", "person_near_moto", 2000), ("group-still", "gathering", 30000)):
        require(len(history[key]) == 1, f"Expected exactly one {key} occurrence")
        item = history[key][0]
        identifier = item["occurrence_id"]
        signal = observed[key]["signals"].get(identifier)
        require(signal and signal["observed_duration_ms"] >= threshold and item["kind"] == kind
                and item["status"] == "ended" and item["end_reason"] == "source_ended",
                f"Live signal or occurrence timing/closure failed: {key}")
        require(item["person_track_ids"] == signal["person_track_ids"], "Track IDs differ from Live")
        if key == "near-open":
            require(item["roi_id"] == cases[key]["roi_id"] and item["vehicle_track_id"]
                    and item["vehicle_track_id"] == signal["vehicle_track_id"], "Near-moto ROI or target differs")
        else:
            require(item["roi_id"] is None and len(item["person_track_ids"]) >= 3
                    and item["group_id"] == signal["group_id"], "Gathering group identity differs")
        proofs[key] = {"occurrence_id": identifier, "kind": kind,
                       "live_duration_ms": signal["observed_duration_ms"], "end_duration_ms": item["observed_duration_ms"],
                       "people": len(item["person_track_ids"]), "snapshot_status": media(origin, identifier, "snapshot", token),
                       "clip_status": media(origin, identifier, "clip", token)}
    run_compose("stop", "ai-worker")
    require(source_state() == source_before, "18082 services changed during the test")
    report = {"origin": origin, "project": project, "release": manifest["run"],
              "positives": proofs, "negative_cases": ["near-closed", "group-moving", "group-disabled"],
              "moving_track_samples": len(movement), "moving_span_px": round(max(movement) - min(movement), 1),
              "closed_schedule_track_samples": observed["near-closed"]["near_scene_samples"],
              "last_sequences": {name: value["last_sequence"] for name, value in observed.items()},
              "original_sample": source_video.name, "original_occurrences": [row["kind"] for row in history["original"]]}
    write_json(folder / "result.json", report)
    (PARENT / "current.txt").write_text(str(folder), encoding="utf-8")
    print(f"PASS two positive and three negative scenarios. Preview: {origin}/events?view=behaviors", flush=True)


if __name__ == "__main__":
    main()
