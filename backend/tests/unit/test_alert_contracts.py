from copy import deepcopy
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, ValidationError
import pytest

ROOT = Path(__file__).resolve().parents[3] / "docs/contracts"


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def test_approved_v2_defaults_and_optional_v1_attributes_are_valid():
    for schema_name, fixture in (
        ("events-config-schema-v2.json", "examples/events-config-v2.json"),
        ("event-attributes-schema-v1.1.json", "examples/event-attributes-v1.1.json"),
    ):
        schema = read(schema_name)
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(read(fixture))
    validator = Draft202012Validator(read("event-attributes-schema-v1.1.json"))
    validator.validate({})
    validator.validate({"roi_name": "Tên vùng cũ"})
    assert set(read("examples/events-config-v2.json")["risk"]["levels_by_event_type"].values()) == {"HIGH"}


@pytest.mark.parametrize("path", ["../full.jpg", "/full.jpg", "C:/full.jpg", "events\\full.jpg"])
def test_evidence_profile_rejects_unsafe_media_paths(path):
    sample = read("examples/event-attributes-v1.1.json")
    sample["evidence"]["full_snapshot_path"] = path
    with pytest.raises(ValidationError):
        Draft202012Validator(read("event-attributes-schema-v1.1.json")).validate(sample)


@pytest.mark.parametrize("section,key,value", [
    ("grouping", "window_seconds", 0), ("risk", "mode", "automatic"),
    ("timing", "cooldown_scope", "track"),
])
def test_v2_rejects_invalid_or_legacy_policy(section, key, value):
    sample = deepcopy(read("examples/events-config-v2.json"))
    sample[section][key] = value
    with pytest.raises(ValidationError):
        Draft202012Validator(read("events-config-schema-v2.json")).validate(sample)
