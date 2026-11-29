"""Seed and verify the isolated eight-camera preview on the local machine."""
import json
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:18082/api/v1"

def prepare_clips():
    import cv2
    dest = ROOT / "infra/.runtime/wall-clips"
    dest.mkdir(parents=True, exist_ok=True)
    samples = [ROOT / "media/samples" / f"BEN DINH CAM 102_2026_01_{suffix}.mp4"
               for suffix in ("15_6AM_46_27", "21_8PM_22_20")]
    for source_index, path in enumerate(samples):
        for segment in range(4):
            output = dest / f"view-{1 + source_index * 4 + segment}.mp4"
            if output.is_file():
                continue
            cap = cv2.VideoCapture(str(path))
            scratch = output.with_suffix(".part.mp4")
            writer = cv2.VideoWriter(str(scratch), cv2.VideoWriter_fourcc(*"mp4v"), 5, (480, 270))
            try:
                if not cap.isOpened() or not writer.isOpened():
                    raise RuntimeError(f"Could not prepare clip from {path.name}")
                cap.set(cv2.CAP_PROP_POS_FRAMES, segment * 70)
                for index in range(220):
                    ok, frame = cap.read()
                    if not ok:
                        raise ValueError(f"Sample too short: {path.name}")
                    if index % 5 == 0:
                        writer.write(cv2.resize(frame, (480, 270), interpolation=cv2.INTER_AREA))
            finally:
                cap.release()
                writer.release()
            scratch.replace(output)


def request(path, token=None, body=None, *, jpeg=False, method=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    payload = json.dumps(body).encode() if body is not None else None
    with urlopen(Request(BASE + path, payload, headers, method=method), timeout=15) as response:
        if jpeg:
            return response.headers.get_content_type() == "image/jpeg" and response.read().startswith(b"\xff\xd8")
        return json.loads(response.read()) if response.status != 204 else None


def main():
    env = dict(line.split("=", 1) for line in (ROOT / "infra/.runtime/wall-preview.env").read_text().splitlines()
               if line and not line.startswith("#") and "=" in line)
    if env["WEB_PORT"] != "18082":
        raise ValueError("Expected the isolated wall preview")
    token = request("/auth/token", body={
        "username": env["BOOTSTRAP_ADMIN_USERNAME"], "password": env["BOOTSTRAP_ADMIN_PASSWORD"],
    })["access_token"]
    names = [f"Mẫu {period} · đoạn {i}" for period in ("ngày", "đêm") for i in range(1, 5)]
    existing = {cam["name"]: cam for cam in request("/cameras", token)}
    if set(existing) - set(names):
        raise RuntimeError("Preview contains other cameras")
    prepare_clips()
    targets = {}
    for index, name in enumerate(names, start=1):
        if not (ROOT / f"infra/.runtime/wall-clips/view-{index}.mp4").is_file():
            raise FileNotFoundError(f"Missing preview clip {index}")
        cam = existing.get(name) or request("/cameras", token, {
            "name": name, "source_type": "file", "source_uri": f"demo/view-{index}.mp4", "enabled": False,
        })
        targets[cam["public_id"]] = cam
    previous = {}
    for cid in targets:
        endpoint = f"/cameras/{cid}"
        old = request(endpoint + "/live-frame", token)
        previous[cid] = old["camera_session_id"] if old else None
        if targets[cid]["enabled"]:
            request(endpoint, token, {"enabled": False}, method="PATCH")
    if any(cam["enabled"] for cam in targets.values()):
        time.sleep(7)
    for cid in targets:
        request(f"/cameras/{cid}", token, {"enabled": True}, method="PATCH")
    seen = {cid: set() for cid in targets}
    sessions = {}
    readable = set()
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        for cid in targets:
            endpoint = f"/cameras/{cid}/live-frame"
            frame = request(endpoint, token)
            if not frame or frame["camera_session_id"] == previous[cid]:
                continue
            assert frame["camera_id"] == cid
            sessions[cid] = frame["camera_session_id"]
            sequence = frame["frame_sequence"]
            seen[cid].add(sequence)
            if cid not in readable:
                try:
                    if request(endpoint + f"/image?frame_sequence={sequence}", token, jpeg=True):
                        readable.add(cid)
                except HTTPError as error:
                    if error.code != 404:
                        raise
        if len(readable) == 8 and len(set(sessions.values())) == 8 and all(len(values) >= 2 for values in seen.values()):
            print("PASS: 8 sessions, 8 distinct camera IDs, 8 authenticated JPEGs and advancing sequences for all 8.")
            return
        time.sleep(.2)
    raise RuntimeError(f"Readable JPEGs: {len(readable)}/8, advancing: {sum(len(v) >= 2 for v in seen.values())}/8")


if __name__ == "__main__":
    main()
