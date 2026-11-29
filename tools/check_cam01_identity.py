"""Read-only identity check across complete CAM01 playback sessions on 60381."""

import argparse
import json
import time
from urllib.request import Request, urlopen

from rehearse_behavior_release import ROOT, request, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=65)
    args = parser.parse_args()
    require(40 <= args.seconds <= 180, "Observation must be between 40 and 180 seconds")
    folder = ROOT / "infra/.runtime/behavior-rule-check/6c3442cd07"
    catalog = json.loads((folder / "business-cameras.json").read_text(encoding="utf-8"))
    origin = catalog["origin"]
    require(origin == "http://127.0.0.1:60381", "Only the 60381 preview is allowed")
    camera_id = catalog["cameras"][0]["public_id"]
    environment = dict(line.split("=", 1) for line in
                       (folder / "test-private.env").read_text().splitlines() if "=" in line)
    token = request(origin, "/auth/token", method="POST", body={
        "username": environment["BOOTSTRAP_ADMIN_USERNAME"],
        "password": environment["BOOTSTRAP_ADMIN_PASSWORD"],
    })["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    sessions = {}
    deadline = time.monotonic() + args.seconds
    last = None
    while time.monotonic() < deadline:
        endpoint = f"{origin}/api/v1/cameras/{camera_id}/live-frame-v2"
        with urlopen(Request(endpoint, headers=headers), timeout=8) as response:
            frame = json.load(response) if response.status == 200 else None
        if frame is not None:
            session, sequence = frame["camera_session_id"], frame["frame_sequence"]
            if (session, sequence) != last:
                record = sessions.setdefault(session, {"first_sequence": sequence, "last_sequence": sequence,
                                                       "person_ids": [], "samples": 0})
                record["last_sequence"] = sequence
                record["samples"] += 1
                for item in frame["objects"]:
                    if item["class_name"] == "person" and item["canonical_track_id"] not in record["person_ids"]:
                        record["person_ids"].append(item["canonical_track_id"])
                last = session, sequence
        time.sleep(0.04)
    complete = [entry for entry in sessions.values()
                if entry["first_sequence"] <= 4 and entry["last_sequence"] >= 90]
    result = {"seconds": args.seconds, "complete_sessions": len(complete), "sessions": sessions}
    output = folder / f"cam01-live-identity-{time.time_ns()}.json"
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    require(len(complete) >= 2, f"Only {len(complete)} complete sessions observed; see {output}")
    require(all(len(entry["person_ids"]) == 1 for entry in complete),
            f"The CAM01 person changed identity inside a playback session; see {output}")
    print(f"PASS CAM01 kept one person ID in {len(complete)} complete playback sessions")
    print(output)


if __name__ == "__main__":
    main()
