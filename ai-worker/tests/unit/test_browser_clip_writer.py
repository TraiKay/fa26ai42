from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import subprocess

import numpy as np
import pytest

from app.media import browser_clip_writer as module
from app.media.browser_clip_writer import BrowserClipWriter


class Pipe(BytesIO):
    def close(self):
        self.closed_by_writer = True


def fake_encoder(monkeypatch, *, result=0, timeout=False, broken_close=False):
    stdin = Pipe()
    if broken_close:
        def broken():
            raise BrokenPipeError()
        stdin.close = broken
    calls = []
    def wait(timeout=None):
        calls.append(timeout)
        if timeout is not None and timeout_flag:
            raise subprocess.TimeoutExpired('ffmpeg', timeout)
        return result
    timeout_flag = timeout
    process = SimpleNamespace(stdin=stdin, wait=wait, killed=False)
    process.kill = lambda: setattr(process, 'killed', True)
    def popen(arguments, **kwargs):
        target = Path(arguments[-1])
        target.write_bytes(b'test encoder output')
        process.arguments = arguments
        return process
    monkeypatch.setattr(module, 'WINDOWS_NATIVE_H264', False)
    monkeypatch.setattr(module.subprocess, 'Popen', popen)
    return process, calls


def test_linux_writer_pads_odd_frames_and_publishes_only_after_close(tmp_path, monkeypatch):
    process, _ = fake_encoder(monkeypatch)
    writer = BrowserClipWriter(tmp_path, 'event/clip.mp4', (5, 3), 10)
    target = tmp_path / 'event/clip.mp4'
    assert not target.exists()
    writer.write(np.ones((3, 5, 3), dtype=np.uint8))
    assert len(process.stdin.getvalue()) == 4 * 6 * 3
    assert 'libx264' in process.arguments and 'veryfast' in process.arguments and '+faststart' in process.arguments
    writer.close()
    assert target.is_file() and not writer.pending.exists()
    assert process.stdin.closed_by_writer


@pytest.mark.parametrize('size,fps', [((0, 10), 10), ((10, 10), 0)])
def test_invalid_size_or_fps_is_rejected(tmp_path, size, fps):
    with pytest.raises(ValueError):
        BrowserClipWriter(tmp_path, 'clip.mp4', size, fps)


def test_clip_path_cannot_escape_or_replace_completed_file(tmp_path):
    with pytest.raises(ValueError):
        BrowserClipWriter(tmp_path, '../escape.mp4', (10,10), 1)
    (tmp_path / 'clip.mp4').write_bytes(b'completed')
    with pytest.raises(FileExistsError):
        BrowserClipWriter(tmp_path, 'clip.mp4', (10,10), 1)
    assert (tmp_path / 'clip.mp4').read_bytes() == b'completed'


def test_invalid_frame_rejected_and_abort_does_not_publish(tmp_path, monkeypatch):
    fake_encoder(monkeypatch)
    writer = BrowserClipWriter(tmp_path, 'clip.mp4', (4,4), 1)
    with pytest.raises(ValueError):
        writer.write(np.zeros((3,4,3), dtype=np.uint8))
    writer.close(publish=False)
    assert not writer.target.exists() and writer.pending.exists()


@pytest.mark.parametrize('mode', ['exit', 'timeout', 'missing', 'conflict', 'broken-pipe'])
def test_encoder_failure_never_publishes_partial_clip(tmp_path, monkeypatch, mode):
    process, calls = fake_encoder(monkeypatch, result=1 if mode in ('exit','broken-pipe') else 0,
                                  timeout=mode == 'timeout', broken_close=mode == 'broken-pipe')
    writer = BrowserClipWriter(tmp_path, 'clip.mp4', (4,4), 1)
    if mode == 'missing':
        writer.pending.rename(tmp_path / 'saved-partial.mp4')
    if mode == 'conflict':
        writer.target.write_bytes(b'already-completed')
    with pytest.raises(OSError):
        writer.close()
    if mode == 'timeout':
        assert process.killed and calls == [60, None]
    if mode == 'conflict':
        assert writer.target.read_bytes() == b'already-completed'
    else:
        assert not writer.target.exists()
