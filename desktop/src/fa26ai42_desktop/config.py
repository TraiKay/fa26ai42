"""Client-side configuration management for FA26AI42 desktop viewer."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse, urlunparse

DEFAULT_SERVER_URL = "http://127.0.0.1:18082"
DEFAULT_HEALTH_TIMEOUT_SECONDS = 3.0
APP_STORAGE_DIR_NAME = "FA26AI42"


@dataclass(frozen=True)
class DesktopConfig:
    """Non-secret client launcher configuration stored locally per Windows user."""

    server_url: str = DEFAULT_SERVER_URL
    maximized: bool = True


def get_data_dir() -> Path:
    """Return writable per-user directory for WebView2 cache and client settings."""
    override = os.environ.get("FA26AI42_DESKTOP_DATA_DIR", "").strip()
    if override:
        return Path(override)
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return Path(local_app_data) / APP_STORAGE_DIR_NAME
    return Path.home() / "AppData" / "Local" / APP_STORAGE_DIR_NAME


def get_config_path() -> Path:
    """Return path to client.json configuration file."""
    override = os.environ.get("FA26AI42_DESKTOP_CONFIG", "").strip()
    if override:
        return Path(override)
    return get_data_dir() / "client.json"


def get_webview_data_dir() -> Path:
    """Return writable Edge WebView2 UserDataFolder path."""
    return get_data_dir() / "webview2"


def validate_server_url(raw_url: str) -> str:
    """Validate and normalize an HTTP/HTTPS dashboard origin URL without credentials."""
    candidate = raw_url.strip()
    if not candidate:
        raise ValueError("Địa chỉ máy chủ không được để trống.")
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Địa chỉ máy chủ phải bắt đầu bằng http:// hoặc https://.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Không được nhúng tên đăng nhập hoặc mật khẩu vào địa chỉ máy chủ.")
    if not parsed.hostname:
        raise ValueError("Địa chỉ máy chủ thiếu tên miền hoặc IP hợp lệ.")
    if parsed.query or parsed.fragment:
        raise ValueError("Địa chỉ máy chủ không được chứa query string hoặc fragment.")

    clean_path = parsed.path.rstrip("/")
    return urlunparse((parsed.scheme, parsed.netloc, clean_path, "", "", ""))


def load_config(config_path: Path | None = None) -> DesktopConfig:
    """Load persisted desktop settings, applying FA26AI42_SERVER_URL override if set."""
    env_server = os.environ.get("FA26AI42_SERVER_URL", "").strip()
    target = config_path or get_config_path()

    config = DesktopConfig()
    if target.is_file():
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = {}
        if isinstance(raw, dict):
            raw_url = raw.get("server_url")
            maximized = raw.get("maximized")
            server_url = DEFAULT_SERVER_URL
            if isinstance(raw_url, str):
                try:
                    server_url = validate_server_url(raw_url)
                except ValueError:
                    server_url = DEFAULT_SERVER_URL
            config = DesktopConfig(
                server_url=server_url,
                maximized=maximized if isinstance(maximized, bool) else True,
            )

    if env_server:
        return DesktopConfig(
            server_url=validate_server_url(env_server),
            maximized=config.maximized,
        )
    return config


def save_config(config: DesktopConfig, config_path: Path | None = None) -> Path:
    """Persist validated client settings atomically to local storage."""
    normalized_url = validate_server_url(config.server_url)
    target = config_path or get_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "server_url": normalized_url,
        "maximized": bool(config.maximized),
    }
    tmp_path = target.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_path.replace(target)
    return target

