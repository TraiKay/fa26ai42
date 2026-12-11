from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from app.config.events_config import load_events_config
from app.media.evidence_manager import EvidenceManager
from tests.integration.test_evidence_manager import CAMERA_ID, transition

ROOT = Path(__file__).resolve().parents[3]


def test_full_snapshot_and_box_keep_the_capture_frame_when_track_moves(tmp_path):
    config = load_events_config(ROOT / 'config/events.yaml').media
    manager = EvidenceManager(tmp_path, config, source_fps=2)
    manager.observe_frame(CAMERA_ID, 1, np.zeros((80, 80, 3), np.uint8))
    start = manager.handle_transition(transition('start', 1)).payload
    descriptor = start['attributes'].get('evidence')
    assert descriptor is not None
    image = cv2.imread(str(tmp_path / descriptor['full_snapshot_path']))
    assert image.shape[:2] == (80, 80) and image.mean() < 5
    assert descriptor['bbox_at_capture'] == start['object']['bbox']
    assert datetime.fromisoformat(descriptor['captured_at']).timestamp() == 1
    manager.observe_frame(CAMERA_ID, 2, np.full((80, 80, 3), 200, np.uint8))
    update = transition('update', 2)
    update.payload['object']['bbox']['x1'] = 20
    enriched = manager.handle_transition(update).payload
    assert enriched['attributes']['evidence'] == descriptor
    assert cv2.imread(str(tmp_path / descriptor['full_snapshot_path'])).mean() < 5


def test_delayed_transition_uses_matching_frame_not_latest(tmp_path):
    config = load_events_config(ROOT / 'config/events.yaml').media
    manager = EvidenceManager(tmp_path, config, source_fps=2)
    manager.observe_frame(CAMERA_ID, 1, np.zeros((80, 80, 3), np.uint8))
    manager.observe_frame(CAMERA_ID, 2, np.full((80, 80, 3), 200, np.uint8))
    start = manager.handle_transition(transition('start', 1)).payload
    descriptor = start['attributes'].get('evidence')
    assert descriptor is not None
    assert cv2.imread(str(tmp_path / descriptor['full_snapshot_path'])).mean() < 5


def test_snapshot_failure_keeps_the_event_and_does_not_publish_bad_descriptor(tmp_path, monkeypatch):
    config = load_events_config(ROOT / 'config/events.yaml').media
    manager = EvidenceManager(tmp_path, config, source_fps=2)
    manager.observe_frame(CAMERA_ID, 1, np.zeros((80, 80, 3), np.uint8))
    monkeypatch.setattr(cv2, 'imwrite', lambda *_: False)
    monkeypatch.setattr(cv2, 'imencode', lambda *_: (False, None))
    start = manager.handle_transition(transition('start', 1)).payload
    assert start['lifecycle'] == 'start'
    assert start['media']['snapshot_path'] is None
    assert 'evidence' not in start['attributes']


def test_capture_timestamp_matches_millisecond_event_contract(tmp_path):
    config = load_events_config(ROOT / 'config/events.yaml').media
    manager = EvidenceManager(tmp_path, config, source_fps=2)
    timestamp = 1800000000.123456
    manager.observe_frame(CAMERA_ID, timestamp, np.zeros((80, 80, 3), np.uint8))
    enriched = manager.handle_transition(transition('start', timestamp)).payload
    assert datetime.fromisoformat(enriched['attributes']['evidence']['captured_at']).microsecond == 123000
