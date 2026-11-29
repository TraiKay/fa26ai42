"""Create a local deployment environment without replacing an existing file."""

import argparse
import secrets
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--web-port", type=int, default=8080)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    target = args.output or root / ".env"
    if not 1024 <= args.web_port <= 65535:
        raise ValueError("Web port must be in 1024..65535")
    template = (root / ".env.example").read_text(encoding="utf-8")
    for key in ("DATABASE_PASSWORD", "JWT_SECRET", "BOOTSTRAP_ADMIN_PASSWORD"):
        template = template.replace(f"{key}=\n", f"{key}={secrets.token_urlsafe(36)}\n")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as stream:
        stream.write(template + f"\nWEB_PORT={args.web_port}\n")
    print(f"Deployment environment created at {target}.")


if __name__ == "__main__":
    main()
