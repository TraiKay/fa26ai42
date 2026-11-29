from pathlib import Path
from threading import Event

import pytest
from app import runtime


@pytest.mark.parametrize("loop,source_type,count", [("1", "file", 2), ("0", "file", 1), ("1", "rtsp", 1)])
def test_simulation_repeats_only_files_when_explicitly_enabled(monkeypatch, loop, source_type, count):
    monkeypatch.setenv("SIMULATE_VIDEO_LOOP", loop)
    calls = []
    stop = Event()
    def session(*_):
        calls.append(True)
        if len(calls) == count:
            stop.set()
        return "eof"
    monkeypatch.setattr(runtime, "run_camera", session)
    runtime.process_camera(None, {"source_type": source_type}, [], stop, Path("."))
    assert len(calls) == count


def test_reload_exits_simulation_without_replay(monkeypatch):
    monkeypatch.setenv("SIMULATE_VIDEO_LOOP", "1")
    monkeypatch.setattr(runtime, "run_camera", lambda *_: "reload")
    assert runtime.process_camera(None, {"source_type": "file"}, [], Event(), Path(".")) == "reload"
