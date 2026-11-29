from pathlib import Path

import pytest

from fa26ai42_backend.alert_dispatch import read_alert_snapshot


@pytest.mark.parametrize(("path", "data", "expected"), [
    (None, None, None),
    ("../snapshot.jpg", None, None),
    ("missing.jpg", None, None),
    ("invalid.jpg", b"invalid", None),
    ("truncated.jpg", b"\xff\xd8\xffsample", None),
    ("large.jpg", b"\xff\xd8\xff" + b"x" * 20 + b"\xff\xd9", None),
    ("snapshot.jpg", b"\xff\xd8\xffsample\xff\xd9", b"\xff\xd8\xffsample\xff\xd9"),
])
def test_snapshot_is_a_bounded_jpeg_in_media_root(tmp_path, monkeypatch, path, data, expected):
    monkeypatch.setattr("fa26ai42_backend.alert_dispatch.MAX_JPEG_BYTES", 16)
    if data is not None:
        (tmp_path / path).write_bytes(data)
    assert read_alert_snapshot(tmp_path, path) == expected


def test_snapshot_read_error_falls_back_to_text(tmp_path, monkeypatch):
    (tmp_path / "snapshot.jpg").touch()

    def deny_open(*_):
        raise PermissionError("dummy path")

    monkeypatch.setattr(Path, "open", deny_open)
    assert read_alert_snapshot(tmp_path, "snapshot.jpg") is None
