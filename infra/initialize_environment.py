"""Create a local deployment environment without replacing an existing file."""

import argparse
import secrets
from pathlib import Path

RANDOM_SECRET_KEYS = ("DATABASE_PASSWORD", "JWT_SECRET")


def validate_admin_password(password: str) -> str:
    """Validate optional admin password against backend security bounds."""
    if "\r" in password or "\n" in password:
        raise ValueError("Admin password must not contain newline characters")
    if not password.strip() or not 8 <= len(password) <= 1024:
        raise ValueError("Admin password must be 8..1024 characters and not blank")
    return password


def validate_admin_username(username: str) -> str:
    """Validate optional admin bootstrap username."""
    cleaned = username.strip()
    if "\r" in cleaned or "\n" in cleaned or not 1 <= len(cleaned) <= 64:
        raise ValueError("Admin username must be 1..64 characters on a single line")
    return cleaned


def render_environment(
    template: str,
    *,
    web_port: int = 8080,
    admin_username: str = "admin",
    admin_password: str | None = None,
) -> tuple[str, str, bool]:
    """Populate secrets and runtime options from .env.example template."""
    if not 1024 <= web_port <= 65535:
        raise ValueError("Web port must be in 1024..65535")
    resolved_user = validate_admin_username(admin_username)
    custom_password = admin_password is not None
    resolved_password = (
        validate_admin_password(admin_password)
        if admin_password is not None
        else secrets.token_urlsafe(36)
    )
    rendered = template
    for key in RANDOM_SECRET_KEYS:
        rendered = rendered.replace(f"{key}=\n", f"{key}={secrets.token_urlsafe(36)}\n")
    rendered = rendered.replace("BOOTSTRAP_ADMIN_PASSWORD=\n", f"BOOTSTRAP_ADMIN_PASSWORD={resolved_password}\n")
    if "BOOTSTRAP_ADMIN_USERNAME=admin\n" in rendered:
        rendered = rendered.replace("BOOTSTRAP_ADMIN_USERNAME=admin\n", f"BOOTSTRAP_ADMIN_USERNAME={resolved_user}\n")
    else:
        rendered = rendered + f"\nBOOTSTRAP_ADMIN_USERNAME={resolved_user}\n"
    rendered = rendered + f"\nWEB_PORT={web_port}\n"
    return rendered, resolved_user, custom_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a local .env file from .env.example.")
    parser.add_argument("--output", type=Path, help="Target env file path (defaults to repository .env).")
    parser.add_argument("--web-port", type=int, default=8080, help="Nginx host port (1024..65535).")
    parser.add_argument("--admin-username", default="admin", help="Initial admin username (default: admin).")
    parser.add_argument(
        "--admin-password",
        default=None,
        help="Optional initial admin password (8..1024 chars). Random if omitted.",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    target = args.output or root / ".env"
    template = (root / ".env.example").read_text(encoding="utf-8")
    rendered, resolved_user, custom_password = render_environment(
        template,
        web_port=args.web_port,
        admin_username=args.admin_username,
        admin_password=args.admin_password,
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as stream:
        stream.write(rendered)
    print(f"Deployment environment created at {target} (WEB_PORT={args.web_port}).")
    password_note = (
        "custom --admin-password value"
        if custom_password
        else f"randomly generated BOOTSTRAP_ADMIN_PASSWORD inside {target.name}"
    )
    print(f"Initial admin account '{resolved_user}' configured using {password_note}.")


if __name__ == "__main__":
    main()


if __name__ == "__main__":
    main()
