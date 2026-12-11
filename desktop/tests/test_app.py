from __future__ import annotations

from pathlib import Path

import pytest

from fa26ai42_desktop import app as desktop_app
from fa26ai42_desktop.config import DesktopConfig
from fa26ai42_desktop.health import HealthCheckResult
from fa26ai42_desktop.setup_page import build_connection_page_html


class _FakeWindow:
    def __init__(self, *, fail_fullscreen: bool = False) -> None:
        self.loaded_urls: list[str] = []
        self.fullscreen_toggled = 0
        self.fail_fullscreen = fail_fullscreen

    def load_url(self, url: str) -> None:
        self.loaded_urls.append(url)

    def toggle_fullscreen(self) -> None:
        if self.fail_fullscreen:
            raise RuntimeError("fullscreen unsupported")
        self.fullscreen_toggled += 1


def test_build_connection_page_html_escapes_inputs() -> None:
    plain = build_connection_page_html("http://127.0.0.1:18082")
    assert "Nhập địa chỉ máy chủ nội bộ FA26AI42" in plain
    assert 'value="http://127.0.0.1:18082"' in plain

    with_err = build_connection_page_html('http://127.0.0.1:18082"x', "<script>alert(1)</script>")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in with_err
    assert "<script>alert(1)</script>" not in with_err
    assert 'value="http://127.0.0.1:18082&quot;x"' in with_err


def test_desktop_bridge_connect_save_errors_and_fullscreen(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("FA26AI42_DESKTOP_DATA_DIR", str(tmp_path / "app-data"))
    bridge = desktop_app.DesktopBridge(
        DesktopConfig(),
        health_checker=lambda url: HealthCheckResult(
            ok=url.endswith(":18082"),
            server_url=url,
            message="ok" if url.endswith(":18082") else "unreachable",
        ),
    )

    assert bridge.toggle_fullscreen() == {"ok": False}

    invalid = bridge.connect_server("not-http")
    assert invalid["ok"] is False

    unhealthy = bridge.connect_server("http://127.0.0.1:9999")
    assert unhealthy == {"ok": False, "server_url": "http://127.0.0.1:9999", "message": "unreachable"}

    assert bridge.connect_server("http://192.168.1.50:18082/") == {
        "ok": True,
        "server_url": "http://192.168.1.50:18082",
        "message": "ok",
    }

    fake_win = _FakeWindow()
    bridge.attach_window(fake_win)
    assert bridge.connect_server("http://127.0.0.1:18082/")["ok"] is True
    assert fake_win.loaded_urls == ["http://127.0.0.1:18082"]
    assert bridge.toggle_fullscreen() == {"ok": True}
    assert fake_win.fullscreen_toggled == 1

    bad_win = _FakeWindow(fail_fullscreen=True)
    bridge.attach_window(bad_win)
    assert bridge.toggle_fullscreen() == {"ok": False}

    monkeypatch.setattr(desktop_app, "save_config", lambda _cfg: (_ for _ in ()).throw(OSError("disk full")))
    save_err = bridge.connect_server("http://127.0.0.1:18082")
    assert save_err["ok"] is False
    assert "disk full" in save_err["message"]


def test_parse_cli_args_and_run_desktop_app(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    opts = desktop_app.parse_cli_args(["--server", "http://10.0.0.2:18082", "--setup", "--windowed", "--debug"])
    assert opts == desktop_app.LaunchOptions(
        server_override="http://10.0.0.2:18082",
        setup=True,
        windowed=True,
        debug=True,
    )

    monkeypatch.setenv("FA26AI42_DESKTOP_DATA_DIR", str(tmp_path / "desk"))
    monkeypatch.delenv("FA26AI42_SERVER_URL", raising=False)

    created: list[dict[str, object]] = []
    started: list[dict[str, object]] = []
    fake_win = _FakeWindow()

    def fake_create_window(**kwargs):
        created.append(kwargs)
        return fake_win

    def fake_start(**kwargs):
        started.append(kwargs)

    monkeypatch.setattr(desktop_app.webview, "create_window", fake_create_window)
    monkeypatch.setattr(desktop_app.webview, "start", fake_start)

    # 1. Server healthy -> loads direct URL in WebView2
    monkeypatch.setattr(
        desktop_app,
        "check_server_health",
        lambda url: HealthCheckResult(ok=True, server_url=url, message="ok"),
    )
    assert desktop_app.run_desktop_app([]) == 0
    assert created[-1]["url"] == "http://127.0.0.1:18082"
    assert created[-1]["html"] is None
    assert created[-1]["maximized"] is True
    assert desktop_app.webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] is False
    assert started[-1]["gui"] == "edgechromium"
    assert started[-1]["private_mode"] is False

    # 2. Server unreachable -> renders setup HTML with error banner
    monkeypatch.setattr(
        desktop_app,
        "check_server_health",
        lambda url: HealthCheckResult(ok=False, server_url=url, message="connection failed"),
    )
    assert desktop_app.run_desktop_app(["--windowed"]) == 0
    assert created[-1]["url"] is None
    assert "connection failed" in str(created[-1]["html"])
    assert created[-1]["maximized"] is False

    # 3. Valid --server + --setup -> opens setup page prefilled without failing
    assert desktop_app.run_desktop_app(["--server", "http://192.168.1.99:18082/", "--setup"]) == 0
    assert created[-1]["url"] is None
    assert 'value="http://192.168.1.99:18082"' in str(created[-1]["html"])

    # 4. Invalid --server CLI value -> opens setup page showing validation error
    assert desktop_app.run_desktop_app(["--server", "bad-url"]) == 0
    assert created[-1]["url"] is None
    assert "http://" in str(created[-1]["html"])

