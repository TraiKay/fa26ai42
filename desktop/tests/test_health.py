from __future__ import annotations

import json
import urllib.error
import urllib.request
from email.message import Message

import pytest

from fa26ai42_desktop import health
from fa26ai42_desktop.health import check_server_health


class _FakeResponse:
    def __init__(self, status: int, body: str) -> None:
        self.status = status
        self._body = body.encode("utf-8")

    def read(self, _limit: int) -> bytes:
        return self._body

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_check_server_health_rejects_invalid_url() -> None:
    res = check_server_health("not-a-url")
    assert not res.ok
    assert "http://" in res.message


def test_check_server_health_covers_ready_and_failure_states(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_ok(req: urllib.request.Request, timeout: float = 3.0) -> _FakeResponse:
        assert timeout == 3.0
        if req.full_url.endswith("/health"):
            return _FakeResponse(200, "ok\n")
        return _FakeResponse(200, json.dumps({"openapi": "3.1.0", "paths": {"/api/v1/auth/token": {}}}))

    monkeypatch.setattr(urllib.request, "urlopen", fake_ok)
    ok_res = check_server_health("http://127.0.0.1:18082/")
    assert ok_res.ok
    assert ok_res.server_url == "http://127.0.0.1:18082"

    monkeypatch.setattr(health, "_fetch_text", lambda _url, timeout: (503, "down"))
    res_health_fail = check_server_health("http://127.0.0.1:18082")
    assert not res_health_fail.ok
    assert "503" in res_health_fail.message

    responses = iter([(200, "ok"), (502, "bad gateway")])
    monkeypatch.setattr(health, "_fetch_text", lambda _url, timeout: next(responses))
    res_api_fail = check_server_health("http://127.0.0.1:18082")
    assert not res_api_fail.ok
    assert "502" in res_api_fail.message

    responses_bad_spec = iter([(200, "ok"), (200, json.dumps({"hello": "world"}))])
    monkeypatch.setattr(health, "_fetch_text", lambda _url, timeout: next(responses_bad_spec))
    res_not_fa26 = check_server_health("http://127.0.0.1:18082")
    assert not res_not_fa26.ok
    assert "FA26AI42" in res_not_fa26.message

    def raise_http(_url: str, timeout: float):
        raise urllib.error.HTTPError("http://127.0.0.1:18082/health", 404, "Not Found", Message(), None)

    monkeypatch.setattr(health, "_fetch_text", raise_http)
    res_http_err = check_server_health("http://127.0.0.1:18082")
    assert not res_http_err.ok
    assert "404" in res_http_err.message

    def raise_url(_url: str, timeout: float):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(health, "_fetch_text", raise_url)
    res_url_err = check_server_health("http://127.0.0.1:18082")
    assert not res_url_err.ok
    assert "connection refused" in res_url_err.message

