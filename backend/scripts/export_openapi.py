from __future__ import annotations

import json
import secrets
from pathlib import Path

from fa26ai42_backend.main import create_app
from fa26ai42_backend.settings import Settings


def main() -> None:
    app = create_app(settings=Settings(jwt_secret=secrets.token_urlsafe(32)))
    destination = Path(__file__).resolve().parents[1] / "docs" / "openapi-v1.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(destination)


if __name__ == "__main__":
    main()
