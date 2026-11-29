from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import Field
from sqlalchemy import and_, case, func, or_, select, text
from sqlalchemy.orm import aliased

from fa26ai42_backend.api.dependencies import AdminUser, CurrentUser, DatabaseSession
from fa26ai42_backend.api.events import load_event_response
from fa26ai42_backend.event_groups import (
    LEVEL_RANK, PENDING, canonical_group, grouping_policy, lock_event,
)
from fa26ai42_backend.models import (
    Camera, Event, EventGroup, EventGroupHandlingOperation, Roi,
)
from fa26ai42_backend.schemas import ApiModel, EventResponse

router = APIRouter(prefix="/events", tags=["Nhóm cảnh báo"])
Chip = Literal["pending", "high", "today", "closed", "all"]
STATUSES = ("new", "acknowledged", "resolved", "dismissed", "false_alarm")
RiskLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class GroupSummary(ApiModel):
    group_id: UUID
    revision: int
    camera_id: UUID
    camera_name: str
    roi_id: UUID
    roi_name: str
    event_type: Literal["intrusion", "restricted", "loitering"]
    risk_level: RiskLevel
    event_count: int
    pending_count: int
    handling_counts: dict[str, int]
    active_count: int
    fresh_active_count: int
    ongoing_risk_level: RiskLevel | None
    first_started_at: datetime
    last_started_at: datetime
    today_event_count: int
    representative_event_id: UUID


class GroupPage(ApiModel):
    items: list[GroupSummary]
    next_cursor: str | None
    as_of: datetime
    timezone: Literal["Asia/Saigon"]


class GroupDetail(GroupSummary):
    requested_group_id: UUID
    representative_event: EventResponse
    evidence: dict | None


class GroupOccurrencePage(ApiModel):
    group_id: UUID
    group_revision: int
    items: list[EventResponse]
    next_cursor: str | None
    as_of: datetime


class GroupCount(ApiModel):
    group_count: int
    event_count: int


class GroupCounts(ApiModel):
    as_of: datetime
    timezone: Literal["Asia/Saigon"]
    today_start: datetime
    today_end: datetime
    pending: GroupCount
    high: GroupCount
    today: GroupCount
    closed: GroupCount
    ongoing: GroupCount
    top_ongoing_group_id: UUID | None


class GroupHandlingResult(ApiModel):
    operation_id: UUID
    group_id: UUID
    revision: int
    updated_event_count: int
    remaining_pending_count: int
    handling_status: Literal["resolved", "false_alarm"]
    handled_at: datetime
    replayed: bool
    stream_sync: Literal["pending", "published"]


class GroupHandlingUpdate(ApiModel):
    operation_id: UUID
    expected_revision: int = Field(ge=1)
    expected_pending_count: int = Field(gt=0)
    handling_status: Literal["resolved", "false_alarm"]
    note: str | None = Field(default=None, max_length=2000)


def day_bounds(now):
    local = now.astimezone(timezone(timedelta(hours=7)))
    start = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    return start, start + timedelta(days=1)


def severity_rank(column):
    return case(*[(column == level, rank) for level, rank in LEVEL_RANK.items()], else_=-1)


def cursor_encode(request, payload):
    content = json.dumps({**payload, "expires_at": int(datetime.now(UTC).timestamp()) + 900},
                         sort_keys=True, separators=(",", ":")).encode()
    encoded = base64.urlsafe_b64encode(content).decode().rstrip("=")
    secret = request.app.state.settings.jwt_secret.get_secret_value().encode()
    signature = hmac.new(secret, b"alert-cursor:" + encoded.encode(), hashlib.sha256).hexdigest()
    return encoded + "." + signature


def cursor_decode(request, value, scope):
    try:
        encoded, signature = value.split(".")
        secret = request.app.state.settings.jwt_secret.get_secret_value().encode()
        expected = hmac.new(secret, b"alert-cursor:" + encoded.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("signature")
        payload = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        if payload["scope"] != scope or payload["expires_at"] <= datetime.now(UTC).timestamp():
            raise ValueError("scope or expiry")
        return payload["after"]
    except (ValueError, TypeError, KeyError):
        raise HTTPException(409, "Cursor không còn hợp lệ; tải lại danh sách") from None


def group_query(session, now, camera_id=None, roi_id=None, event_type=None):
    policy = grouping_policy(session)
    start, end = day_bounds(now)
    fresh = and_(Event.status == "active", Event.last_observed_at >= now - timedelta(seconds=policy["active_freshness_seconds"]),
                 Event.last_observed_at <= now)
    stats = select(
        Event.group_id.label("stats_group_id"),
        *[func.count().filter(Event.handling_status == status).label(status) for status in STATUSES],
        func.count().filter(Event.status == "active").label("active_count"),
        func.count().filter(fresh).label("fresh_active_count"),
        func.max(case((fresh, severity_rank(Event.risk_level)), else_=-1)).label("ongoing_rank"),
        func.max(case((fresh, Event.last_observed_at), else_=None)).label("ongoing_last_observed_at"),
        func.count().filter(and_(Event.started_at >= start, Event.started_at < end)).label("today_event_count"),
    ).group_by(Event.group_id).subquery()
    representative = aliased(Event)
    query = select(EventGroup, Camera.public_id.label("camera_public_id"), Camera.name.label("camera_name"),
                   Roi.public_id.label("roi_public_id"), Roi.name.label("roi_name"),
                   representative.event_id.label("representative_uuid"), *[stats.c[key] for key in STATUSES],
                   stats.c.active_count, stats.c.fresh_active_count, stats.c.ongoing_rank,
                   stats.c.ongoing_last_observed_at, stats.c.today_event_count).join(
        Camera, Camera.id == EventGroup.camera_id
    ).join(Roi, Roi.id == EventGroup.roi_id).join(stats, stats.c.stats_group_id == EventGroup.id).join(
        representative, representative.id == EventGroup.representative_event_id
    ).where(EventGroup.merged_into_id.is_(None), EventGroup.deleted_at.is_(None))
    if camera_id is not None:
        query = query.where(Camera.public_id == camera_id)
    if roi_id is not None:
        query = query.where(Roi.public_id == roi_id)
    if event_type is not None:
        query = query.where(EventGroup.event_type == event_type)
    return query, stats, policy


def summary(row):
    data = row._mapping
    group = data[EventGroup]
    ongoing_rank = data["ongoing_rank"]
    return {
        "group_id": group.public_id, "revision": group.revision,
        "camera_id": data["camera_public_id"], "camera_name": data["camera_name"],
        "roi_id": data["roi_public_id"], "roi_name": data["roi_name"], "event_type": group.event_type,
        "risk_level": group.max_risk_level, "event_count": group.event_count, "pending_count": group.pending_count,
        "handling_counts": {status: data[status] for status in STATUSES},
        "active_count": data["active_count"], "fresh_active_count": data["fresh_active_count"],
        "ongoing_risk_level": next((level for level, rank in LEVEL_RANK.items() if rank == ongoing_rank), None),
        "first_started_at": group.first_started_at, "last_started_at": group.last_started_at,
        "today_event_count": data["today_event_count"], "representative_event_id": data["representative_uuid"],
    }


def chip_condition(chip, stats):
    return {
        "pending": EventGroup.pending_count > 0,
        "high": and_(EventGroup.pending_count > 0, EventGroup.max_risk_level.in_(("HIGH", "CRITICAL"))),
        "today": stats.c.today_event_count > 0,
        "closed": EventGroup.pending_count == 0,
        "all": text("true"),
    }[chip]


def scope_key(kind, policy, **filters):
    return json.dumps({"kind": kind, "policy": policy, **filters}, sort_keys=True, default=str)


def require_group(session, group_id):
    group = session.scalar(select(EventGroup).where(EventGroup.public_id == group_id))
    if group is None:
        raise HTTPException(404, "Không tìm thấy nhóm cảnh báo")
    return group


def visible_group(group):
    if group.deleted_at is not None:
        raise HTTPException(404, "Không tìm thấy nhóm cảnh báo")
    return group


@router.get("/groups", response_model=GroupPage)
def list_groups(request: Request, session: DatabaseSession, current_user: CurrentUser,
                camera_id: UUID | None = None, roi_id: UUID | None = None,
                event_type: Literal["intrusion", "restricted", "loitering"] | None = None,
                chip: Chip = "pending", limit: int = Query(default=50, ge=1, le=200),
                cursor: str | None = Query(default=None, max_length=4096)):
    now = datetime.now(UTC)
    query, stats, policy = group_query(session, now, camera_id, roi_id, event_type)
    query = query.where(chip_condition(chip, stats))
    pending = case((EventGroup.pending_count > 0, 1), else_=0)
    rank = severity_rank(EventGroup.max_risk_level)
    scope = scope_key("groups", policy, camera_id=camera_id, roi_id=roi_id, event_type=event_type, chip=chip)
    if cursor:
        after = cursor_decode(request, cursor, scope)
        try:
            at, key = datetime.fromisoformat(after[2]), UUID(after[3])
            query = query.where(or_(pending < after[0],
                and_(pending == after[0], rank < after[1]),
                and_(pending == after[0], rank == after[1], EventGroup.last_started_at < at),
                and_(pending == after[0], rank == after[1], EventGroup.last_started_at == at, EventGroup.public_id > key)))
        except (ValueError, TypeError, IndexError):
            raise HTTPException(409, "Cursor không còn hợp lệ; tải lại danh sách") from None
    rows = session.execute(query.order_by(pending.desc(), rank.desc(), EventGroup.last_started_at.desc(), EventGroup.public_id).limit(limit + 1)).all()
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]._mapping[EventGroup]
        next_cursor = cursor_encode(request, {"scope": scope, "after": [int(last.pending_count > 0), LEVEL_RANK[last.max_risk_level], last.last_started_at.isoformat(), str(last.public_id)]})
    return {"items": [summary(row) for row in rows[:limit]], "next_cursor": next_cursor, "as_of": now, "timezone": "Asia/Saigon"}


@router.get("/counts", response_model=GroupCounts)
def group_counts(session: DatabaseSession, current_user: CurrentUser,
                 camera_id: UUID | None = None, roi_id: UUID | None = None,
                 event_type: Literal["intrusion", "restricted", "loitering"] | None = None):
    now = datetime.now(UTC)
    query, stats, _ = group_query(session, now, camera_id, roi_id, event_type)
    data = query.subquery()
    conditions = {
        "pending": (data.c.pending_count > 0, data.c.pending_count),
        "high": (and_(data.c.pending_count > 0, data.c.max_risk_level.in_(("HIGH", "CRITICAL"))), data.c.pending_count),
        "today": (data.c.today_event_count > 0, data.c.today_event_count),
        "closed": (data.c.pending_count == 0, data.c.event_count),
        "ongoing": (data.c.fresh_active_count > 0, data.c.fresh_active_count),
    }
    expressions = []
    for name, (condition, count) in conditions.items():
        expressions.extend((func.count().filter(condition).label(name + "_groups"),
                            func.coalesce(func.sum(case((condition, count), else_=0)), 0).label(name + "_events")))
    # Include the best ongoing group in the same SQL statement/snapshot as counts.
    # The scalar subquery shares the same scoped relation.
    top = select(data.c.public_id).where(data.c.fresh_active_count > 0).order_by(
        data.c.ongoing_rank.desc(), data.c.ongoing_last_observed_at.desc(), data.c.public_id
    ).limit(1).correlate(None).scalar_subquery()
    combined = session.execute(select(*expressions, top.label("top")).select_from(data)).one()._mapping
    start, end = day_bounds(now)
    return {"as_of": now, "timezone": "Asia/Saigon", "today_start": start, "today_end": end,
            **{name: {"group_count": combined[name + "_groups"], "event_count": combined[name + "_events"]} for name in conditions},
            "top_ongoing_group_id": combined["top"]}


@router.get("/groups/{group_id}", response_model=GroupDetail)
def read_group(group_id: UUID, session: DatabaseSession, current_user: CurrentUser):
    reference = require_group(session, group_id)
    lock_event(session, reference)
    session.refresh(reference)
    group = visible_group(canonical_group(session, reference))
    now = datetime.now(UTC)
    query, _, _ = group_query(session, now)
    row = session.execute(query.where(EventGroup.id == group.id)).one()
    result = summary(row)
    event = load_event_response(session, row._mapping["representative_uuid"])
    return {**result, "requested_group_id": group_id, "representative_event": event,
            "evidence": event.metadata.get("attributes", {}).get("evidence")}


@router.get("/groups/{group_id}/events", response_model=GroupOccurrencePage)
def group_occurrences(group_id: UUID, request: Request, session: DatabaseSession, current_user: CurrentUser,
                      limit: int = Query(default=50, ge=1, le=200),
                      cursor: str | None = Query(default=None, max_length=4096)):
    from fa26ai42_backend.api.events import base_event_query, event_response
    reference = require_group(session, group_id)
    lock_event(session, reference)
    session.refresh(reference)
    group = visible_group(canonical_group(session, reference))
    query = base_event_query().where(Event.group_id == group.id)
    scope = scope_key("occurrences", grouping_policy(session), group_id=group.public_id)
    if cursor:
        after = cursor_decode(request, cursor, scope)
        at, key = datetime.fromisoformat(after[0]), UUID(after[1])
        query = query.where(or_(Event.started_at < at, and_(Event.started_at == at, Event.event_id < key)))
    rows = session.execute(query.order_by(Event.started_at.desc(), Event.event_id.desc()).limit(limit + 1)).all()
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1][0]
        next_cursor = cursor_encode(request, {"scope": scope, "after": [last.started_at.isoformat(), str(last.event_id)]})
    return {"group_id": group.public_id, "group_revision": group.revision,
            "items": [event_response(*row) for row in rows[:limit]], "next_cursor": next_cursor, "as_of": datetime.now(UTC)}


@router.patch("/groups/{group_id}", response_model=GroupHandlingResult, deprecated=True,
              responses={410: {"description": "Thao tác nhóm đã dừng, chỉ replay receipt cũ"}})
def handle_group(group_id: UUID, body: GroupHandlingUpdate, request: Request,
                 session: DatabaseSession, current_user: CurrentUser):
    # Lock even a not-yet-inserted operation UUID to make concurrent retries safe.
    token = int.from_bytes(hashlib.sha256(body.operation_id.bytes).digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": token})
    checksum = hashlib.sha256(json.dumps({"group_id": str(group_id), **body.model_dump(mode="json")},
                                       sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    operation = session.get(EventGroupHandlingOperation, body.operation_id)
    if operation is not None:
        if operation.actor_user_id != current_user.id:
            raise HTTPException(403, "Không có quyền đọc thao tác này")
        if operation.request_checksum != checksum:
            raise HTTPException(409, "Mã thao tác đã được dùng cho nội dung khác")
        return {**{key: value for key, value in operation.result.items() if key not in ("updated_event_ids", "previous_revision")}, "replayed": True}
    raise HTTPException(410, detail={"code": "group_mutation_retired",
                                    "message": "Xử lý từng sự kiện bằng định danh gốc."})


@router.delete("/groups/{group_id}", status_code=204, response_class=Response, deprecated=True,
               responses={401: {"description": "Chưa đăng nhập"}, 403: {"description": "Chỉ admin được xóa"},
                          410: {"description": "Thao tác xóa nhóm đã dừng"}})
def delete_group(group_id: UUID, admin: AdminUser) -> Response:
    raise HTTPException(410, detail={"code": "group_mutation_retired",
                                    "message": "Ẩn từng sự kiện đã xử lý bằng định danh gốc."})
