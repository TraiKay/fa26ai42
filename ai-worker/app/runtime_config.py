from copy import deepcopy
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

from app.zones.zone_manager import Zone, ZoneManager


def merge_config(base: dict, override: dict) -> dict:
    result = deepcopy(base)
    for key, value in override.items():
        if key not in result:
            raise ValueError("Runtime override contains an unsupported field")
        result[key] = merge_config(result[key], value) if isinstance(value, dict) else deepcopy(value)
    return result


def camera_configuration(ai: dict, events: dict, camera_id: str, overrides: list[dict]) -> tuple[dict, dict]:
    ai, events = deepcopy(ai), deepcopy(events)
    for scope, target in (("global", None), ("camera", camera_id)):
        for override in overrides:
            if (override["scope"], override["scope_public_id"]) != (scope, target):
                continue
            validate_scope_override(events, override)
            for key, value in override["config"].items():
                destination = ai if key in ai else events
                destination[key] = merge_config(destination[key], value)
    return ai, events


def validate_scope_override(events: dict, override: dict) -> None:
    if events.get("schema_version") in ("2.0.0", "3.0.0") and override["scope"] != "global":
        if set(override["config"]) & {"risk", "grouping"}:
            raise ValueError("Legacy scoped risk/grouping override requires migration")
        if override["scope"] == "roi" and set(override["config"]) - {"rules", "timing", "media"}:
            raise ValueError("ROI overrides only support rules, timing and media")


def camera_zones(rois: list[dict], width: int, height: int) -> ZoneManager:
    zones = []
    for roi in rois:
        space = roi["coordinate_space"]
        scale_x = width if space["mode"] == "normalized" else width / space["width"]
        scale_y = height if space["mode"] == "normalized" else height / space["height"]
        restricted = roi["rule_type"] == "restricted"
        zones.append(Zone(
            zone_id=roi["public_id"], name=roi["name"], rule_type=roi["rule_type"],
            polygon=tuple((x * scale_x, y * scale_y) for x, y in roi["polygon"]),
            enabled=roi["enabled"],
            groups_watched=frozenset() if restricted else frozenset(roi["groups_watched"]),
            groups_forbidden=frozenset(roi["groups_forbidden"]) if restricted else frozenset(),
            rule_parameters=roi["rule_parameters"],
        ))
    return ZoneManager(zones)


def resolve_source(camera: dict, video_root: Path, environment: dict) -> str:
    uri = camera["source_uri"]
    if camera["source_type"] == "file":
        root = video_root.resolve()
        path = (root / uri).resolve()
        if ":" in uri or "\\" in uri or Path(uri).is_absolute() or not path.is_relative_to(root):
            raise ValueError("Video source must remain below VIDEO_ROOT")
        return str(path)
    parsed = urlsplit(uri)
    if parsed.scheme not in ("rtsp", "rtsps") or not parsed.hostname or parsed.username is not None:
        raise ValueError("Invalid RTSP source")
    if camera["secret_ref"] is not None:
        credential = environment[camera["secret_ref"]]
        username, password = credential.split(":", 1)
        netloc = f"{quote(username, safe='')}:{quote(password, safe='')}@{parsed.netloc}"
        return urlunsplit(parsed._replace(netloc=netloc))
    return uri
