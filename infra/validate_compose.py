"""Exercise the deployed API through Nginx using a dedicated local test environment."""

import argparse
import json
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:18080")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--verify-reload", action="store_true")
    args = parser.parse_args()
    endpoint = urlsplit(args.base_url)
    if (endpoint.scheme != "http" or endpoint.hostname != "127.0.0.1" or endpoint.port is None
            or endpoint.username is not None or endpoint.password is not None
            or endpoint.path or endpoint.query or endpoint.fragment):
        raise ValueError("Smoke validation requires a local deployment")
    values = dict(line.split("=", 1) for line in args.env_file.read_text().splitlines()
                  if line and not line.startswith("#") and "=" in line)
    token = None

    def request(path: str, method: str = "GET", data=None, *, image=False):
        headers = {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        body = None if data is None else json.dumps(data).encode("utf-8")
        if body is not None:
            headers["Content-Type"] = "application/json"
        with urlopen(Request(args.base_url + path, data=body, method=method, headers=headers), timeout=20) as response:
            content = response.read()
            if image:
                assert response.headers.get_content_type() == "image/jpeg"
                assert content.startswith(b"\xff\xd8\xff")
                return
            return json.loads(content) if content else None

    credentials = {
        "username": values["BOOTSTRAP_ADMIN_USERNAME"],
        "password": values["BOOTSTRAP_ADMIN_PASSWORD"],
    }
    token = request("/api/v1/auth/token", "POST", credentials)["access_token"]
    request("/api/v1/auth/me")
    channels = request("/api/v1/alert-channels")
    channel = next((item for item in channels if item["name"] == "Docker smoke dashboard"), None)
    if channel is None:
        channel = request("/api/v1/alert-channels", "POST", {
            "name": "Docker smoke dashboard", "channel_type": "dashboard", "enabled": True,
        })
    queued = request(f"/api/v1/alert-channels/{channel['public_id']}/test-send", "POST")
    assert queued["event_id"] is None and queued["status"] == "pending"
    for _ in range(30):
        rows = request(f"/api/v1/alert-channels/{channel['public_id']}/deliveries")["items"]
        delivered = next(item for item in rows if item["delivery_ref"] == queued["delivery_ref"])
        if delivered["status"] == "sent":
            break
        time.sleep(1)
    else:
        raise RuntimeError("Dashboard test delivery was not processed")
    print("PASS Nginx, login, JWT and alert queue", flush=True)

    cameras = request("/api/v1/cameras")
    camera = next((item for item in cameras if item["name"] == "Docker smoke camera"), None)
    if any(item["enabled"] and item["name"] != "Docker smoke camera" for item in cameras):
        raise RuntimeError("Smoke validation requires its own single-camera deployment")
    if camera is None:
        camera = request("/api/v1/cameras", "POST", {
            "name": "Docker smoke camera", "source_type": "file",
            "source_uri": "samples/BEN DINH CAM 102_2026_01_15_6AM_46_27.mp4", "enabled": False,
        })
    camera_id = camera["public_id"]
    previous_events = {item["event_id"] for item in request("/api/v1/events")}
    previous_frame = request(f"/api/v1/cameras/{camera_id}/live-frame")
    previous_session = previous_frame["camera_session_id"] if previous_frame else None
    request(f"/api/v1/cameras/{camera_id}", "PATCH", {"enabled": False})
    # Let the exporter make the disabled state visible before a repeat run.
    time.sleep(6)
    rois = request(f"/api/v1/cameras/{camera_id}/rois")
    if not any(item["name"] == "Docker smoke ROI" for item in rois):
        request(f"/api/v1/cameras/{camera_id}/rois", "POST", {
            "name": "Docker smoke ROI", "rule_type": "intrusion",
            "polygon": [[0, 0], [1, 0], [1, 1], [0, 1]],
            "coordinate_space": {"width": 1, "height": 1, "mode": "normalized"},
            "groups_watched": ["people", "two_wheelers"], "groups_forbidden": [],
            "rule_parameters": {}, "enabled": True,
        })
    request(f"/api/v1/cameras/{camera_id}", "PATCH", {"enabled": True})
    for _ in range(120):
        metadata = request(f"/api/v1/cameras/{camera_id}/live-frame")
        if metadata and metadata["camera_session_id"] != previous_session:
            try:
                request(f"/api/v1/cameras/{camera_id}/live-frame/image?frame_sequence={metadata['frame_sequence']}", image=True)
                break
            except HTTPError as exc:
                if exc.code != 404:
                    raise
        time.sleep(1)
    else:
        raise RuntimeError("AI worker did not produce a frame")
    for _ in range(60):
        events = [item for item in request("/api/v1/events")
                  if item["camera_id"] == camera_id and item["event_id"] not in previous_events]
        if events:
            break
        time.sleep(1)
    else:
        raise RuntimeError("No security event reached PostgreSQL")
    event = events[0]
    request(f"/api/v1/events/{event['event_id']}/snapshot", image=True)
    for _ in range(30):
        rows = request(f"/api/v1/alert-channels/{channel['public_id']}/deliveries")["items"]
        if any(item["event_id"] == event["event_id"] and item["status"] == "sent" for item in rows):
            break
        time.sleep(1)
    else:
        raise RuntimeError("Security event did not produce a dashboard delivery")
    print("PASS camera config, YOLO, live JPEG, event ingestion and snapshot", flush=True)
    print("PASS new event and dashboard delivery on this run", flush=True)

    stream = Request(args.base_url + "/api/v1/events/stream", headers={"Authorization": f"Bearer {token}"})
    with urlopen(stream, timeout=25) as response:
        assert response.headers.get_content_type() == "text/event-stream"
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            line = response.readline()
            if line.startswith(b": heartbeat"):
                break
            if not line:
                raise RuntimeError("SSE closed before its heartbeat")
        else:
            raise RuntimeError("SSE heartbeat did not arrive")
    print("PASS SSE heartbeat through Nginx", flush=True)
    reload_result = None
    if args.verify_reload:
        previous_session_id = metadata["camera_session_id"]
        changed_sessions = []
        for debounce in (1.2, 1.3):
            revision = request("/api/v1/config-revisions", "POST", {
                "scope": "global", "scope_public_id": None, "config_version": "1.1.0",
                "config": {"timing": {"debounce_seconds": debounce}},
            })
            for _ in range(60):
                current = request(f"/api/v1/cameras/{camera_id}/live-frame")
                if current and current["camera_session_id"] != previous_session_id:
                    previous_session_id = current["camera_session_id"]
                    changed_sessions.append(previous_session_id)
                    break
                time.sleep(1)
            else:
                raise RuntimeError("AI worker did not reload its runtime configuration")
        assert len(set(changed_sessions)) == 2
        reload_result = {"camera_sessions": changed_sessions, "revision": revision["revision"],
                         "expected_debounce_seconds": 1.3}
        print("PASS two config revisions create new AI sessions, including reload while processing", flush=True)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps({
            "base_url": args.base_url, "camera_id": camera_id,
            "camera_session_id": metadata["camera_session_id"],
            "event_id": event["event_id"], "dashboard_channel_id": channel["public_id"],
            "jwt": "passed", "live_jpeg": "passed", "snapshot": "passed",
            "event_delivery": "passed", "sse_heartbeat": "passed",
            "runtime_reload": reload_result,
        }, indent=2), encoding="utf-8")
    print("Docker smoke passed.", flush=True)


if __name__ == "__main__":
    main()
