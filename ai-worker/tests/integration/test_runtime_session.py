import hashlib
import json
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import cv2
import numpy as np
import pytest

from app import runtime
from app.pipeline import AIPipeline
from app.tracking.track_state_manager import PersonMotoRules, TrackStateManager
from app.video.source import FramePacket
from app.zones.zone_manager import ZoneManager


@pytest.mark.parametrize("reload_config", [False, True])
@pytest.mark.parametrize("behavior_tracking", [False, True])
def test_session_finishes_evidence_at_eof_or_closes_source_on_reload(tmp_path, monkeypatch, capsys, reload_config, behavior_tracking):
    source_root = Path(__file__).resolve().parents[3]
    (tmp_path / "config").mkdir()
    for name in ("ai.yaml", "events.yaml", "behaviors.yaml"):
        (tmp_path / "config" / name).write_bytes((source_root / "config" / name).read_bytes())
    monkeypatch.setenv("ENABLE_BEHAVIOR_TRACKING", "1" if behavior_tracking else "0")
    camera_id, roi_id = str(uuid4()), str(uuid4())
    camera = {"public_id": camera_id, "source_type": "file", "source_uri": "sample.mp4", "secret_ref": None,
        "rois": [{"public_id": roi_id, "name": "Vùng", "rule_type": "intrusion", "enabled": True,
            "polygon": [[0, 0], [1, 0], [1, 1], [0, 1]],
            "coordinate_space": {"mode": "normalized", "width": 1, "height": 1},
            "groups_watched": ["people"], "groups_forbidden": [], "rule_parameters": {}}]}
    snapshot = {"cameras": [camera], "overrides": []}
    raw = json.dumps(snapshot)
    frame = np.zeros((64, 64, 3), np.uint8)
    packets = iter([FramePacket(frame, number, timestamp)
                    for number, timestamp in ((1, 0), (2, 1.1), (3, 2.2))])
    source = SimpleNamespace(fps=5, closed=False)
    source.read = lambda: next(packets, None)
    source.close = lambda: setattr(source, "closed", True)
    monkeypatch.setattr(runtime, "MP4VideoSource", lambda _: source)

    def pipeline(config, _root, *, recovery=None):
        if behavior_tracking:
            assert recovery == {"recovery_seconds": 5.0, "recovery_distance_ratio": 0.12}
        else:
            assert recovery is None
        states = TrackStateManager(class_names=config.class_names, class_groups=config.class_groups,
            class_vote_window=3, id_recovery_window_frames=3, id_recovery_iou_threshold=0.3,
            id_recovery_distance_pixels=20, person_moto_rules=PersonMotoRules(False, 80, 0.3, 2, 2),
            **(recovery or {}))
        tracker = SimpleNamespace(update=lambda *_: [SimpleNamespace(
            track_id=1, bbox=(10, 10, 30, 50), confidence=0.9, class_id=3)])
        return AIPipeline(SimpleNamespace(detect=lambda _: []), tracker, states, ZoneManager([]))

    monkeypatch.setattr(runtime, "build_pipeline", pipeline)
    for key, value in {
        "MEDIA_ROOT": str(tmp_path / "media"), "VIDEO_ROOT": str(tmp_path / "media"),
        "HEARTBEAT_PATH": str(tmp_path / "heartbeat"), "WORKER_CONFIG_KEY": "worker-runtime-v1",
        "REDIS_EVENT_STREAM": "security-events-v1", "REDIS_LIVE_FRAME_PREFIX": "live-frame-v1",
    }.items():
        monkeypatch.setenv(key, value)
    events, metadata = [], {}
    redis = SimpleNamespace(
        get=lambda _: "changed" if reload_config else raw,
        set=lambda key, value: metadata.update({key: json.loads(value)}),
        xadd=lambda stream, fields: events.append(json.loads(fields["payload"])),
    )
    stop = Event()
    if reload_config:
        stop.set()
    assert runtime.run_camera(redis, camera, snapshot["overrides"], stop, tmp_path) == (
        "reload" if reload_config else "eof")
    assert source.closed
    if reload_config:
        assert not events and not metadata
        return
    assert [item["lifecycle"] for item in events] == ["start", "end"]
    assert metadata[f"live-frame-v1:{camera_id}"]["frame_sequence"] >= 1
    digest = events[0]["attributes"]["config_snapshot_sha256"]
    assert events[0]["attributes"]["risk_policy"]["configuration_checksum"] == digest
    assert events[0]["risk"]["score"] == events[-1]["risk"]["score"] == 70
    archived = tmp_path / "media/config-snapshots" / f"{digest}.json"
    assert hashlib.sha256(archived.read_bytes()).hexdigest() == digest
    assert ("behaviors" in json.loads(archived.read_text(encoding="utf-8"))) is behavior_tracking
    frame_rates = [json.loads(line) for line in capsys.readouterr().err.splitlines() if line.startswith('{"event": "frame_rates"')]
    if behavior_tracking:
        assert len(frame_rates) == 1
        assert frame_rates[0]["source_fps"] == pytest.approx(2 / 2.2, abs=0.001)
        assert frame_rates[0]["processed_fps"] > 0
        assert frame_rates[0]["skipped_frames"] == 0
    else:
        assert not frame_rates
    for item in events:
        assert (tmp_path / "media" / item["media"]["snapshot_path"]).is_file()
    clip = tmp_path / "media" / events[-1]["media"]["clip_path"]
    capture = cv2.VideoCapture(str(clip))
    try:
        assert capture.read()[0]
    finally:
        capture.release()
