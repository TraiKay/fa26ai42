"""Edge WebView2 desktop launcher for the FA26AI42 security dashboard."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Any, Protocol

import webview

from fa26ai42_desktop.config import (
    DesktopConfig,
    get_webview_data_dir,
    load_config,
    save_config,
    validate_server_url,
)
from fa26ai42_desktop.health import HealthCheckResult, check_server_health
from fa26ai42_desktop.setup_page import build_connection_page_html

APP_WINDOW_TITLE = "FA26AI42 · Giám sát an ninh khu dân cư"
DEFAULT_WIDTH = 1366
DEFAULT_HEIGHT = 800
MIN_WIDTH = 375
MIN_HEIGHT = 600


class WindowLike(Protocol):
    """Minimal WebView window interface exposed to DesktopBridge."""

    def load_url(self, url: str) -> None: ...
    def toggle_fullscreen(self) -> None: ...


@dataclass(frozen=True)
class LaunchOptions:
    """Parsed command-line options for the desktop client."""

    server_override: str | None = None
    setup: bool = False
    windowed: bool = False
    debug: bool = False


class DesktopBridge:
    """JS-Python bridge exposed to WebView2 setup and desktop controls."""

    def __init__(self, initial_config: DesktopConfig, health_checker=check_server_health) -> None:
        self._config = initial_config
        self._health_checker = health_checker
        self._window: WindowLike | None = None

    def attach_window(self, window: WindowLike) -> None:
        """Bind active pywebview window instance after creation."""
        self._window = window

    def connect_server(self, raw_url: str) -> dict[str, Any]:
        """Validate, health-check, persist server_url, and navigate into dashboard."""
        try:
            normalized = validate_server_url(raw_url)
        except ValueError as exc:
            return {"ok": False, "server_url": raw_url, "message": str(exc)}

        result: HealthCheckResult = self._health_checker(normalized)
        if not result.ok:
            return {"ok": False, "server_url": normalized, "message": result.message}

        updated = DesktopConfig(server_url=normalized, maximized=self._config.maximized)
        try:
            save_config(updated)
        except OSError as exc:
            return {"ok": False, "server_url": normalized, "message": f"Không lưu được cấu hình: {exc}"}

        self._config = updated
        if self._window is not None:
            self._window.load_url(normalized)
        return {"ok": True, "server_url": normalized, "message": result.message}

    def toggle_fullscreen(self) -> dict[str, bool]:
        """Toggle native borderless fullscreen on the host desktop window."""
        if self._window is None:
            return {"ok": False}
        try:
            self._window.toggle_fullscreen()
        except Exception:
            return {"ok": False}
        return {"ok": True}


def parse_cli_args(argv: list[str] | None = None) -> LaunchOptions:
    """Parse desktop client CLI flags."""
    parser = argparse.ArgumentParser(prog="fa26ai42-desktop")
    parser.add_argument("--server", dest="server_override", default=None, help="Override target FA26AI42 server URL.")
    parser.add_argument("--setup", action="store_true", help="Open server connection setup screen before connecting.")
    parser.add_argument("--windowed", action="store_true", help="Start in a normal window instead of maximized.")
    parser.add_argument("--debug", action="store_true", help="Enable WebView2 developer tools for diagnostics.")
    args = parser.parse_args(argv)
    return LaunchOptions(
        server_override=args.server_override,
        setup=bool(args.setup),
        windowed=bool(args.windowed),
        debug=bool(args.debug),
    )


def run_desktop_app(argv: list[str] | None = None) -> int:
    """Launch the WebView2 desktop client window pointing to the configured server."""
    options = parse_cli_args(argv)
    config = load_config()

    initial_error = ""
    effective_url = config.server_url
    if options.server_override:
        try:
            effective_url = validate_server_url(options.server_override)
            config = DesktopConfig(server_url=effective_url, maximized=config.maximized)
        except ValueError as exc:
            initial_error = str(exc)

    if not initial_error and not options.setup:
        probe = check_server_health(effective_url)
        start_direct = probe.ok
        if not probe.ok:
            initial_error = probe.message
    else:
        start_direct = False

    bridge = DesktopBridge(config)
    storage_dir = get_webview_data_dir()
    storage_dir.mkdir(parents=True, exist_ok=True)

    # Keep window.open(/stream) inside the Edge WebView2 window instead of spawning an external browser.
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False

    window = webview.create_window(
        title=APP_WINDOW_TITLE,
        url=effective_url if start_direct else None,
        html=None if start_direct else build_connection_page_html(effective_url, initial_error),
        js_api=bridge,
        width=DEFAULT_WIDTH,
        height=DEFAULT_HEIGHT,
        min_size=(MIN_WIDTH, MIN_HEIGHT),
        maximized=False if options.windowed else config.maximized,
        background_color="#0b111b",
    )
    bridge.attach_window(window)
    webview.start(
        gui="edgechromium",
        private_mode=False,
        storage_path=str(storage_dir),
        debug=options.debug,
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run_desktop_app())

