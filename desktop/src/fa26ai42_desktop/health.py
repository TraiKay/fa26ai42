"""Server reachability check before displaying the hidden FA26AI42 dashboard."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from fa26ai42_desktop.config import DEFAULT_HEALTH_TIMEOUT_SECONDS, validate_server_url


@dataclass(frozen=True)
class HealthCheckResult:
    """Outcome of probing frontend and backend readiness on target server."""

    ok: bool
    server_url: str
    message: str


def _fetch_text(url: str, timeout: float) -> tuple[int, str]:
    request = urllib.request.Request(url, headers={"Accept": "application/json, text/plain"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        status = getattr(response, "status", 200)
        body = response.read(262144).decode("utf-8", errors="replace")
        return int(status), body


def check_server_health(
    raw_server_url: str,
    timeout: float = DEFAULT_HEALTH_TIMEOUT_SECONDS,
) -> HealthCheckResult:
    """Verify both Nginx static shell (/health) and FastAPI (/api/v1/openapi.json) respond."""
    try:
        server_url = validate_server_url(raw_server_url)
    except ValueError as exc:
        return HealthCheckResult(ok=False, server_url=raw_server_url.strip(), message=str(exc))

    try:
        health_status, _ = _fetch_text(f"{server_url}/health", timeout=timeout)
        if health_status != 200:
            return HealthCheckResult(
                ok=False,
                server_url=server_url,
                message=f"Máy chủ phản hồi mã HTTP {health_status} tại /health.",
            )

        api_status, api_body = _fetch_text(f"{server_url}/api/v1/openapi.json", timeout=timeout)
        if api_status != 200:
            return HealthCheckResult(
                ok=False,
                server_url=server_url,
                message=f"API máy chủ chưa sẵn sàng (HTTP {api_status}).",
            )
        spec = json.loads(api_body)
        if not isinstance(spec, dict) or "paths" not in spec:
            return HealthCheckResult(
                ok=False,
                server_url=server_url,
                message="Phản hồi từ địa chỉ này không phải máy chủ FA26AI42 hợp lệ.",
            )
    except urllib.error.HTTPError as exc:
        return HealthCheckResult(
            ok=False,
            server_url=server_url,
            message=f"Máy chủ trả về lỗi HTTP {exc.code}.",
        )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return HealthCheckResult(
            ok=False,
            server_url=server_url,
            message=f"Không kết nối được máy chủ FA26AI42 ({exc}).",
        )

    return HealthCheckResult(
        ok=True,
        server_url=server_url,
        message="Đã kết nối máy chủ FA26AI42 sẵn sàng.",
    )

