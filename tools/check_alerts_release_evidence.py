"""Read-only authenticated evidence check for a real event after the approved cutover."""
from datetime import UTC, datetime
import json
from pathlib import Path
from urllib.request import Request, urlopen

from prepare_alerts_rollout import ROOT


def main():
    folder = (ROOT / "infra/.runtime/alerts-cutover/current.txt").read_text().strip()
    folder = Path(folder)
    release = json.loads((folder / "approved-release.json").read_text())
    assert release["approval_received"] and release["choice"] == "keep_media"
    env = dict(line.split("=", 1) for line in (folder / "source-schema-private.env").read_text().splitlines())
    base = "http://127.0.0.1:18082/api/v1"

    def fetch(path, token=None, data=None, headers=None):
        headers = dict(headers or {})
        if token:
            headers["Authorization"] = "Bearer " + token
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = Request(base + path, headers=headers, data=json.dumps(data).encode() if data is not None else None)
        with urlopen(request, timeout=30) as response:
            return response.status, response.read(), dict(response.headers)

    token = json.loads(fetch("/auth/token", data={"username": env["BOOTSTRAP_ADMIN_USERNAME"],
                                                "password": env["BOOTSTRAP_ADMIN_PASSWORD"]})[1])["access_token"]
    events = json.loads(fetch("/events?limit=100", token)[1])
    event = next(item for item in events if item["metadata"].get("attributes", {}).get("risk_policy", {}).get("mode")
                 == "manual_per_type" and item["status"] == "ended" and item["clip_path"])
    assert event["risk_level"] == "HIGH" and event["risk_score"] == 70
    assert ":" in event["canonical_track_id"]
    evidence = event["metadata"]["attributes"]["evidence"]
    assert evidence, "Full-frame metadata missing"
    event_id = event["event_id"]
    _, image, _ = fetch(f"/events/{event_id}/full-snapshot", token)
    assert image.startswith(b"\xff\xd8")
    status, partial, headers = fetch(f"/events/{event_id}/clip", token, headers={"Range": "bytes=0-1023"})
    response_headers = {name.lower(): value for name, value in headers.items()}
    assert status == 206 and len(partial) == 1024 and response_headers.get("content-range", "").startswith("bytes 0-1023/"), {
        "status": status, "bytes": len(partial), "content_range": response_headers.get("content-range")}
    range_status = status
    status, clip, _ = fetch(f"/events/{event_id}/clip", token)
    assert status == 200 and b"ftyp" in clip[:32]
    target = folder / f"api-event-{event_id}.mp4"
    if target.exists():
        assert target.read_bytes() == clip
    else:
        with target.open("xb") as stream:
            stream.write(clip)
    report = {"checked_at": datetime.now(UTC).isoformat(), "event_id": event_id, "canonical_track_id": event["canonical_track_id"],
              "risk_level": event["risk_level"], "risk_score": event["risk_score"], "manual_policy": True,
              "ended": True, "full_snapshot_JPEG": True, "full_snapshot_bytes": len(image), "evidence": evidence,
              "clip_authenticated_GET": True, "clip_range_status": range_status,
              "clip_bytes": len(clip), "downloaded_clip": target.name, "no_handling_or_config_write": True}
    (folder / "new-evidence-check.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
