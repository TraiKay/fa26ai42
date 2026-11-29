"""Prepare the local preview from the owner's copied WSL videos."""
from pathlib import Path
from validate_camera_wall import ROOT, request


def main():
    env = dict(line.split("=", 1) for line in (ROOT / "infra/.runtime/wall-preview.env").read_text().splitlines()
               if line and not line.startswith("#") and "=" in line)
    if env["WEB_PORT"] != "18082":
        raise ValueError("Expected isolated preview on port 18082")
    videos = sorted((ROOT / "media/simulation-business").glob("*.mp4"))
    if not videos or len(videos) > 8:
        raise ValueError("Provide between one and eight simulation videos")
    token = request("/auth/token", body={"username": env["BOOTSTRAP_ADMIN_USERNAME"],
                                        "password": env["BOOTSTRAP_ADMIN_PASSWORD"]})["access_token"]
    cameras = request("/cameras", token)
    names = [f"CAM {index:02d} · Video giả lập" for index in range(1, len(videos) + 1)]
    allowed = set(names) | {f"Mẫu {period} · đoạn {i}" for period in ("ngày", "đêm") for i in range(1, 5)}
    if any(cam["enabled"] and cam["name"] not in allowed for cam in cameras):
        raise ValueError("Preview has other enabled cameras. Review them before changing sources.")
    for cam in cameras:
        if cam["enabled"] and cam["name"] not in names:
            request(f"/cameras/{cam['public_id']}", token, {"enabled": False}, method="PATCH")
    existing = {cam["name"]: cam for cam in cameras}
    manifest = []
    for name, path in zip(names, videos):
        body = {"name": name, "source_type": "file",
                "source_uri": f"simulation-business/{path.name}", "enabled": True}
        old = existing.get(name)
        cam = request(f"/cameras/{old['public_id']}" if old else "/cameras",
                      token, body, method="PATCH" if old else "POST")
        manifest.append({"camera": name, "public_id": cam["public_id"], "video": path.name})
    import json
    (ROOT / "infra/.runtime/business-simulation.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Configured {len(manifest)} video cameras. Playback loops in the preview worker.")


if __name__ == "__main__":
    main()
