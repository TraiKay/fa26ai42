from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.config.events_config import load_events_config
from app.media import evidence_manager as module
from app.media.evidence_manager import EvidenceManager
from tests.integration.test_evidence_manager import CAMERA_ID, EVENT_ID, transition

ROOT = Path(__file__).resolve().parents[3]
FRAME = np.zeros((80, 80, 3), dtype=np.uint8)


def manager(root, **changes):
    config = replace(load_events_config(ROOT / 'config/events.yaml').media, **changes)
    return EvidenceManager(root, config, source_fps=2)


def test_invalid_fps_root_missing_or_backward_frames_are_rejected(tmp_path):
    config = load_events_config(ROOT / 'config/events.yaml').media
    with pytest.raises(ValueError):
        EvidenceManager(tmp_path, config, source_fps=0)
    with pytest.raises(ValueError):
        manager(tmp_path, relative_root=tmp_path.parent / 'outside')
    media = manager(tmp_path)
    with pytest.raises(RuntimeError):
        media.handle_transition(transition('start', 1))
    media.observe_frame(CAMERA_ID, 2, FRAME)
    with pytest.raises(ValueError):
        media.observe_frame(CAMERA_ID, 1, FRAME)


def test_duplicate_start_keeps_descriptor_and_reset_releases_state(tmp_path):
    media = manager(tmp_path)
    media.observe_frame(CAMERA_ID, 1, FRAME)
    started = media.handle_transition(transition('start', 1)).payload
    media.observe_frame(CAMERA_ID, 2, FRAME + 200)
    repeated = media.handle_transition(transition('start', 2)).payload
    assert repeated['attributes']['evidence'] == started['attributes']['evidence']
    media.observe_frame('other-camera', 3, FRAME)
    media.reset()
    with pytest.raises(RuntimeError):
        media.handle_transition(transition('start', 4))


def test_disabled_media_missing_update_and_unfinished_flush(tmp_path):
    media = manager(tmp_path, snapshot_enabled=False, full_snapshot_enabled=False, clip_enabled=False)
    media.observe_frame(CAMERA_ID, 1, FRAME)
    start = media.handle_transition(transition('start', 1)).payload
    assert start['media']['snapshot_path'] is None and 'evidence' not in start['attributes']
    assert 'evidence' not in media.handle_transition(transition('start', 1)).payload['attributes']
    other = transition('update', 2)
    other.payload['event_id'] = 'unknown-event'
    assert media.handle_transition(other).payload['media']['clip_path'] is None
    assert media.handle_transition(transition('end', 3)).payload['media']['clip_path'] is None
    media.flush()
    assert not list(tmp_path.rglob('*.mp4'))


def test_capture_evicted_from_buffer_never_uses_a_newer_image(tmp_path):
    media = manager(tmp_path, pre_event_seconds=0)
    media.observe_frame(CAMERA_ID, 1, FRAME)
    media.observe_frame(CAMERA_ID, 2, FRAME + 200)
    start = media.handle_transition(transition('start', 1)).payload
    assert start['media']['snapshot_path'] is None and 'evidence' not in start['attributes']
    media.flush()


@pytest.mark.parametrize('failure', ['bbox', 'existing', 'disk', 'opencv'])
def test_full_snapshot_failure_never_overwrites_evidence_or_loses_event(tmp_path, monkeypatch, failure):
    media = manager(tmp_path)
    media.observe_frame(CAMERA_ID, 1, FRAME)
    data = transition('start', 1)
    target = tmp_path / 'media/events' / EVENT_ID / 'full.jpg'
    if failure == 'bbox':
        data.payload['object']['bbox']['x2'] = 1000
    if failure == 'existing':
        target.parent.mkdir(parents=True)
        target.write_bytes(b'keep-original')
    if failure == 'disk':
        def fail_write(*_):
            raise OSError('Test disk full')
        monkeypatch.setattr(Path, 'write_bytes', fail_write)
    if failure == 'opencv':
        def fail_encode(*_):
            raise cv2.error('Test encoder failure')
        monkeypatch.setattr(cv2, 'imencode', fail_encode)
    result = media.handle_transition(data).payload
    assert result['lifecycle'] == 'start' and 'evidence' not in result['attributes']
    if failure == 'existing':
        assert target.read_bytes() == b'keep-original'


@pytest.mark.parametrize('failure', ['open', 'write', 'abort', 'finalize'])
def test_clip_io_failure_isolated_from_event_lifecycle(tmp_path, monkeypatch, failure):
    class FailingWriter:
        def __init__(self, *args):
            if failure == 'open':
                raise OSError('Test missing encoder')
        def write(self, frame):
            if failure in ('write', 'abort'):
                raise OSError('Test broken pipe')
        def close(self, *, publish=True):
            if failure == 'abort' or (failure == 'finalize' and publish):
                raise OSError('Test finalization failure')
    monkeypatch.setattr(module, 'BrowserClipWriter', FailingWriter)
    media = manager(tmp_path, post_event_seconds=0)
    media.observe_frame(CAMERA_ID, 1, FRAME)
    media.handle_transition(transition('start', 1))
    ended = media.handle_transition(transition('end', 2)).payload
    assert ended['lifecycle'] == 'end'
    assert not (tmp_path / ended['media']['clip_path']).exists()
