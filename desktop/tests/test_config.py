from __future__ import annotations

import json
from pathlib import Path

import pytest

from fa26ai42_desktop.config import (
    DEFAULT_SERVER_URL,
    DesktopConfig,
    get_config_path,
    get_data_dir,
    get_webview_data_dir,
    load_config,
    save_config,
    validate_server_url,
)


def test_directories_and_config_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    custom_dir = tmp_path / "custom-data"
    monkeypatch.setenv("FA26AI42_DESKTOP_DATA_DIR", str(custom_dir))
    monkeypatch.delenv("FA26AI42_DESKTOP_CONFIG", raising=False)
    assert get_data_dir() == custom_dir
    assert get_config_path() == custom_dir / "client.json"
    assert get_webview_data_dir() == custom_dir / "webview2"

    explicit_cfg = tmp_path / "override.json"
    monkeypatch.setenv("FA26AI42_DESKTOP_CONFIG", str(explicit_cfg))
    assert get_config_path() == explicit_cfg

    monkeypatch.delenv("FA26AI42_DESKTOP_DATA_DIR", raising=False)
    monkeypatch.delenv("FA26AI42_DESKTOP_CONFIG", raising=False)
    local_app = tmp_path / "LocalApp"
    monkeypatch.setenv("LOCALAPPDATA", str(local_app))
    assert get_data_dir() == local_app / "FA26AI42"

    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))
    assert get_data_dir() == tmp_path / "home" / "AppData" / "Local" / "FA26AI42"


def test_validate_server_url_accepts_clean_origins_and_rejects_bad_inputs() -> None:
    assert validate_server_url(" http://127.0.0.1:18082/ ") == "http://127.0.0.1:18082"
    assert validate_server_url("https://192.168.1.25:8443/sub/") == "https://192.168.1.25:8443/sub"

    for bad_url in [
        "   ",
        "ftp://127.0.0.1:18082",
        "127.0.0.1:18082",
        "http://admin:secret@127.0.0.1:18082",
        "http://admin@127.0.0.1:18082",
        "http://:18082",
        "http://127.0.0.1:18082/?token=1",
        "http://127.0.0.1:18082/#hash",
    ]:
        with pytest.raises(ValueError):
            validate_server_url(bad_url)


def test_load_and_save_config_handles_corrupt_files_and_env_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("FA26AI42_SERVER_URL", raising=False)
    cfg_path = tmp_path / "sub" / "client.json"

    assert load_config(cfg_path) == DesktopConfig(server_url=DEFAULT_SERVER_URL, maximized=True)

    saved_path = save_config(DesktopConfig(server_url="http://192.168.1.9:18082/", maximized=False), cfg_path)
    assert saved_path == cfg_path
    assert load_config(cfg_path) == DesktopConfig(server_url="http://192.168.1.9:18082", maximized=False)

    cfg_path.write_text("{not-json", encoding="utf-8")
    assert load_config(cfg_path) == DesktopConfig(server_url=DEFAULT_SERVER_URL, maximized=True)

    cfg_path.write_text("[]", encoding="utf-8")
    assert load_config(cfg_path) == DesktopConfig(server_url=DEFAULT_SERVER_URL, maximized=True)

    cfg_path.write_text(
        json.dumps({"server_url": "http://user:pass@bad", "maximized": "yes"}),
        encoding="utf-8",
    )
    assert load_config(cfg_path) == DesktopConfig(server_url=DEFAULT_SERVER_URL, maximized=True)

    cfg_path.write_text(json.dumps({"server_url": 123, "maximized": False}), encoding="utf-8")
    assert load_config(cfg_path) == DesktopConfig(server_url=DEFAULT_SERVER_URL, maximized=False)

    monkeypatch.setenv("FA26AI42_SERVER_URL", "http://10.0.0.5:18082/")
    assert load_config(cfg_path) == DesktopConfig(server_url="http://10.0.0.5:18082", maximized=False)

