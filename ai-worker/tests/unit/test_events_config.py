from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.config.events_config import EventsConfig, load_events_config


REUSE_PROJECT_ROOT = Path(__file__).resolve().parents[3]


def test_load_real_events_config_preserves_locked_values() -> None:
    config = load_events_config(REUSE_PROJECT_ROOT / "config" / "events.yaml")

    assert isinstance(config, EventsConfig)
    assert config.rules.loitering.duration_seconds == 30
    assert config.timing.end_grace_seconds == 2
    assert config.dedup_fields == (
        "camera_id",
        "roi_id",
        "event_type",
        "canonical_track_id",
    )
    assert config.risk.base_scores["intrusion"] == 70
    assert config.risk.level_for(75) == "CRITICAL"
    assert config.media.relative_root.as_posix() == "media/events"


def test_loader_rejects_non_contiguous_risk_levels(tmp_path: Path) -> None:
    source = REUSE_PROJECT_ROOT / "config" / "events.yaml"
    data = json.loads(source.read_text(encoding="utf-8"))
    data["risk"]["levels"][1]["minimum"] = 30
    path = tmp_path / "events.yaml"
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError, match="contiguous"):
        load_events_config(path)


def test_loader_rejects_absolute_media_root(tmp_path: Path) -> None:
    source = REUSE_PROJECT_ROOT / "config" / "events.yaml"
    data = json.loads(source.read_text(encoding="utf-8"))
    data["media"]["relative_root"] = "C:/events"
    path = tmp_path / "events.yaml"
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError, match="relative_root"):
        load_events_config(path)
