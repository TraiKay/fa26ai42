"""Transactional occurrence grouping, with stable public aliases and one lock order."""
from __future__ import annotations

import hashlib
import json
from datetime import timedelta

from sqlalchemy import case, func, select, text, update
from sqlalchemy.orm import Session

from fa26ai42_backend.models import ConfigRevision, Event, EventGroup
from fa26ai42_backend.configuration import defaults

PENDING = ("new", "acknowledged")
LEVEL_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}


def grouping_policy(session: Session) -> dict:
    policy = defaults()[1]["grouping"]
    revision = session.scalar(select(ConfigRevision).where(
        ConfigRevision.scope == "global", ConfigRevision.is_active.is_(True)
    ))
    if revision is not None:
        policy.update(revision.config.get("grouping", {}))
    return policy


def lock_key(session: Session, camera_id: int, roi_id: int, event_type: str) -> None:
    token = f"event-group:{camera_id}:{roi_id}:{event_type}".encode()
    lock = int.from_bytes(hashlib.sha256(token).digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": lock})


def lock_event(session: Session, event: Event | EventGroup) -> None:
    lock_key(session, event.camera_id, event.roi_id, event.event_type)


def refresh_group(session: Session, group: EventGroup, *, force_revision=False) -> None:
    session.flush()
    rank = case(*[(Event.risk_level == level, value) for level, value in LEVEL_RANK.items()], else_=-1)
    representative = session.scalar(select(Event).where(Event.group_id == group.id).order_by(
        rank.desc(), Event.started_at.desc(), Event.event_id.desc()
    ).limit(1))
    first, last, total, pending = session.execute(select(
        func.min(Event.started_at), func.max(Event.started_at), func.count(),
        func.count().filter(Event.handling_status.in_(PENDING)),
    ).where(Event.group_id == group.id)).one()
    values = {
        "first_started_at": first,
        "last_started_at": last,
        "event_count": total,
        "pending_count": pending,
        "max_risk_level": representative.risk_level,
        "representative_event_id": representative.id,
    }
    changed = any(getattr(group, key) != value for key, value in values.items())
    for key, value in values.items():
        setattr(group, key, value)
    if changed or force_revision:
        group.revision += 1
    session.flush()


def attach_event(session: Session, event: Event, *, force_revision=False) -> EventGroup:
    """Caller holds the scope lock before locking event rows, including backfill."""
    if event.group_id is not None:
        group = session.get(EventGroup, event.group_id)
        refresh_group(session, group, force_revision=force_revision)
        return group
    window = grouping_policy(session)["window_seconds"]
    gap = timedelta(seconds=window)
    groups = session.scalars(select(EventGroup).where(
        EventGroup.camera_id == event.camera_id, EventGroup.roi_id == event.roi_id,
        EventGroup.event_type == event.event_type, EventGroup.merged_into_id.is_(None),
        EventGroup.deleted_at.is_(None),
        EventGroup.grouping_window_seconds == window,
        EventGroup.first_started_at <= event.started_at + gap,
        EventGroup.last_started_at >= event.started_at - gap,
    ).order_by(EventGroup.id).with_for_update()).all()
    if not groups:
        group = EventGroup(
            camera_id=event.camera_id, roi_id=event.roi_id, event_type=event.event_type,
            first_started_at=event.started_at, last_started_at=event.started_at,
            event_count=1, pending_count=int(event.handling_status in PENDING),
            max_risk_level=event.risk_level, representative_event_id=event.id,
            revision=1, grouping_window_seconds=window,
        )
        session.add(group)
        session.flush()
        event.group_id = group.id
        session.flush()
        return group
    group = groups[0]
    for merged in groups[1:]:
        session.execute(update(Event).where(Event.group_id == merged.id).values(group_id=group.id))
        merged.merged_into_id = group.id
        merged.revision += 1
    event.group_id = group.id
    refresh_group(session, group, force_revision=True)
    return group


def refresh_legacy_group(session: Session, event: Event, *, force_revision=False) -> None:
    """Refresh historical membership without ever attaching an ungrouped event."""
    if event.group_id is not None:
        group = session.get(EventGroup, event.group_id)
        refresh_group(session, group, force_revision=force_revision)


def canonical_group(session: Session, group: EventGroup) -> EventGroup:
    seen = set()
    while group.merged_into_id is not None:
        if group.id in seen:
            raise RuntimeError("Cycle in event group aliases")
        seen.add(group.id)
        group = session.get(EventGroup, group.merged_into_id)
    return group


def backfill_groups(session: Session, *, dry_run=True, batch_size=500) -> dict:
    """Read historical inventory only; independent alerts must not be regrouped."""
    if not dry_run:
        raise ValueError("Alert grouping is retired; backfill is read-only")
    missing = session.scalar(select(func.count()).select_from(Event).where(Event.group_id.is_(None)))
    return {"dry_run": True, "ungrouped_event_count": missing, "assigned_event_count": 0}
