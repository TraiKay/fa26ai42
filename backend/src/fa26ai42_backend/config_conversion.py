"""Explicit, reviewable v1-to-v2 revisions; never rewrite historical rows."""
from __future__ import annotations

import copy
import hashlib
from uuid import UUID

from sqlalchemy import select, text

from fa26ai42_backend.configuration import config_checksum, defaults, validate_override, validate_active_scopes
from fa26ai42_backend.models import ConfigRevision, User
from fa26ai42_backend.schemas import reject_sensitive_keys


def plan_conversion(session) -> dict:
    items, blockers = [], []
    for row in session.scalars(select(ConfigRevision).where(ConfigRevision.is_active).order_by(ConfigRevision.id)):
        if row.config_version in ("2.0.0", "2.1.0", "3.0.0", "3.1.0"):
            continue
        config = copy.deepcopy(row.config)
        removed_risk = "risk" in config
        config.pop("risk", None)
        if row.scope == "global" and removed_risk:
            config["risk"] = {"levels_by_event_type": defaults()[1]["risk"]["levels_by_event_type"]}
        try:
            reject_sensitive_keys(config, "config")
            validate_override(config, row.scope)
        except ValueError:
            blockers.append({"scope": row.scope, "scope_public_id": str(row.scope_public_id) if row.scope_public_id else None,
                "revision": row.revision, "reason": "Có mục không hợp lệ/cần xử lý riêng; không tự bỏ mục ngoài risk"})
        items.append({"source_id": row.id, "scope": row.scope, "scope_public_id": str(row.scope_public_id) if row.scope_public_id else None,
            "from_revision": row.revision, "from_checksum": row.checksum, "removed_risk": removed_risk, "config": config})
    return {"items": items, "blockers": blockers, "plan_checksum": config_checksum({"items": items, "blockers": blockers})}


def apply_conversion(session, actor_id: int, expected_plan_checksum: str) -> int:
    actor = session.get(User, actor_id)
    if actor is None or actor.role != "admin" or not actor.is_active:
        raise ValueError("An active admin actor is required")
    key = int.from_bytes(hashlib.sha256(b"config-revisions").digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:key)").bindparams(key=key))
    plan = plan_conversion(session)
    if plan["plan_checksum"] != expected_plan_checksum:
        raise ValueError("Conversion plan changed; run dry-run again")
    if plan["blockers"]:
        raise ValueError("Conversion plan has blockers")
    for item in plan["items"]:
        old = session.get(ConfigRevision, item["source_id"])
        old.is_active = False
    session.flush()
    for item in plan["items"]:
        config = item["config"]
        session.add(ConfigRevision(scope=item["scope"], scope_public_id=UUID(item["scope_public_id"]) if item["scope_public_id"] else None,
            revision=item["from_revision"] + 1, config_version="2.0.0", config=config, checksum=config_checksum(config), is_active=True, created_by_user_id=actor_id))
    session.flush()
    # Validate the entire converted tree within this transaction. Any failure rolls it back.
    try:
        active_global = session.scalar(select(ConfigRevision).where(ConfigRevision.scope == "global", ConfigRevision.is_active.is_(True)))
        validate_active_scopes(session, "global", None, active_global.config if active_global else {})
    except ValueError:
        raise ValueError("Converted scopes conflict; review the dry-run plan") from None
    return len(plan["items"])
