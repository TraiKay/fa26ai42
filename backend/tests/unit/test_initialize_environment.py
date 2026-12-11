"""Unit tests for infra/initialize_environment.py."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = ROOT / "infra" / "initialize_environment.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("initialize_environment", SCRIPT_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_render_environment_random_and_custom_admin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_module()
    template = (ROOT / ".env.example").read_text(encoding="utf-8")

    random_text, user_default, is_custom = mod.render_environment(template, web_port=8080)
    assert user_default == "admin"
    assert is_custom is False
    assert "DATABASE_PASSWORD=\n" not in random_text
    assert "JWT_SECRET=\n" not in random_text
    assert "BOOTSTRAP_ADMIN_PASSWORD=\n" not in random_text
    assert "\nWEB_PORT=8080\n" in random_text

    custom_text, user_custom, is_custom = mod.render_environment(
        template,
        web_port=18080,
        admin_username="reviewer",
        admin_password="DemoPassword2026!",
    )
    assert user_custom == "reviewer"
    assert is_custom is True
    assert "BOOTSTRAP_ADMIN_USERNAME=reviewer\n" in custom_text
    assert "BOOTSTRAP_ADMIN_PASSWORD=DemoPassword2026!\n" in custom_text
    assert "\nWEB_PORT=18080\n" in custom_text

    out_env = tmp_path / ".env"
    monkeypatch.setattr(
        "sys.argv",
        ["initialize_environment.py", "--output", str(out_env), "--admin-password", "DemoPassword2026!"],
    )
    mod.main()
    written = out_env.read_text(encoding="utf-8")
    assert "BOOTSTRAP_ADMIN_PASSWORD=DemoPassword2026!\n" in written


@pytest.mark.parametrize("bad_password", ["", "short", "   ", "bad\npass"])
def test_validate_admin_password_rejects_invalid(bad_password: str) -> None:
    mod = _load_module()
    with pytest.raises(ValueError):
        mod.validate_admin_password(bad_password)

