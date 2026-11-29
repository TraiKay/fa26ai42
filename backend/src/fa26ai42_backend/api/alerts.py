"""Individual event/occurrence feed with SQL filtering, keysets and snapshot counts."""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import field_validator, model_validator
from sqlalchemy import BigInteger, Boolean, DateTime, Text, and_, case, cast, func, literal, null, or_, select, union_all
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID

from fa26ai42_backend.alert_visibility import hidden_event_expression
from fa26ai42_backend.api.dependencies import CurrentUser, DatabaseSession
from fa26ai42_backend.api.event_groups import cursor_decode, cursor_encode, day_bounds, severity_rank
from fa26ai42_backend.event_groups import grouping_policy
from fa26ai42_backend.models import BehaviorOccurrence, Camera, Event, EventEvidence, Roi
from fa26ai42_backend.schemas import ApiModel

router = APIRouter(prefix='/alerts', tags=['Cảnh báo độc lập'])
Source = Literal['all','security_event','behavior_occurrence']
SubjectType = Literal['security_event','behavior_occurrence']
Kind = Literal['intrusion','restricted','loitering','long_presence','person_near_moto','gathering']
Status = Literal['active','ended']
Handling = Literal['new','acknowledged','resolved','dismissed','false_alarm']
Risk = Literal['LOW','MEDIUM','HIGH','CRITICAL']
Chip = Literal['pending','high','today','closed','all']
SECURITY_KINDS = frozenset(('intrusion','restricted','loitering'))
SESSION_PREFIX = r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}:.+$'


class AlertFilters(ApiModel):
    source: Source = 'all'
    camera_id: UUID | None = None
    roi_id: UUID | None = None
    kind: Kind | None = None
    status: Status | None = None
    handling_status: Handling | None = None
    risk_level: Risk | None = None
    from_time: datetime | None = None
    to_time: datetime | None = None
    chip: Chip = 'pending'
    camera_session_id: UUID | None = None
    include_hidden: bool = False

    @field_validator('from_time','to_time')
    @classmethod
    def aware_time(cls, value):
        if value is not None:
            if value.utcoffset() is None:
                raise ValueError('Timestamp cần timezone')
            return value.astimezone(UTC)
        return value

    @model_validator(mode='after')
    def valid_scope(self):
        if self.kind and self.source != 'all':
            security = self.kind in SECURITY_KINDS
            if security != (self.source == 'security_event'):
                raise ValueError('Loại không thuộc nguồn cảnh báo')
        if self.from_time is not None and self.to_time is not None and self.from_time >= self.to_time:
            raise ValueError('Khoảng thời gian không hợp lệ')
        return self


def alert_filters(source: Source = 'all', camera_id: UUID | None = None, roi_id: UUID | None = None,
                  kind: Kind | None = None, status: Status | None = None, handling_status: Handling | None = None,
                  risk_level: Risk | None = None, from_time: datetime | None = None, to_time: datetime | None = None,
                  chip: Chip = 'pending', camera_session_id: UUID | None = None, include_hidden: bool = False) -> AlertFilters:
    try:
        return AlertFilters(source=source,camera_id=camera_id,roi_id=roi_id,kind=kind,status=status,
            handling_status=handling_status,risk_level=risk_level,from_time=from_time,to_time=to_time,
            chip=chip,camera_session_id=camera_session_id,include_hidden=include_hidden)
    except ValueError:
        raise HTTPException(422, 'Bộ lọc cảnh báo không hợp lệ') from None


Filters = Annotated[AlertFilters, Depends(alert_filters)]


class AlertItem(ApiModel):
    subject_type: SubjectType
    subject_id: UUID
    event_id: UUID | None
    occurrence_id: UUID | None
    camera_id: UUID
    camera_name: str
    roi_id: UUID | None
    roi_name: str | None
    camera_session_id: UUID | None
    canonical_track_id: str | None
    kind: Kind
    object_class: str | None
    person_track_ids: list[str]
    vehicle_track_id: str | None
    group_id: UUID | None
    started_at: datetime
    last_observed_at: datetime
    ended_at: datetime | None
    present_since: datetime | None
    observed_duration_ms: int | None
    status: Status
    handling_status: Handling
    handled_at: datetime | None
    risk_level: Risk
    has_snapshot: bool
    has_clip: bool
    revision: int | None
    hidden: bool


class AlertPage(ApiModel):
    items: list[AlertItem]
    next_cursor: str | None
    as_of: datetime


class AlertCounts(ApiModel):
    pending: int
    high: int
    today: int
    closed: int
    all: int
    ongoing: int
    top_ongoing_alert: AlertItem | None
    as_of: datetime
    today_start: datetime
    today_end: datetime
    timezone: Literal['Asia/Saigon'] = 'Asia/Saigon'


def alert_union():
    session_id = case((Event.canonical_track_id.op('~')(SESSION_PREFIX),
                       cast(func.split_part(Event.canonical_track_id,':',1),PgUUID)),
                      else_=cast(null(),PgUUID))
    hidden = hidden_event_expression()
    security = select(
        literal('security_event',Text).label('subject_type'), Event.event_id.label('subject_id'),
        Event.event_id, cast(null(),PgUUID).label('occurrence_id'), Camera.public_id.label('camera_id'),
        Camera.name.label('camera_name'), Roi.public_id.label('roi_id'), Roi.name.label('roi_name'),
        session_id.label('camera_session_id'), Event.canonical_track_id, Event.event_type.label('kind'),
        Event.object_class, cast(literal('[]'),JSONB).label('person_track_ids'),
        cast(null(),Text).label('vehicle_track_id'), cast(null(),Text).label('group_id'),
        Event.started_at, Event.last_observed_at, Event.ended_at,
        cast(null(),DateTime(timezone=True)).label('present_since'),
        cast(null(),BigInteger).label('observed_duration_ms'), Event.status, Event.handling_status, Event.handled_at,
        Event.risk_level, or_(Event.snapshot_path.is_not(None),EventEvidence.full_snapshot_path.is_not(None)).label('has_snapshot'),
        Event.clip_path.is_not(None).label('has_clip'), Event.revision, hidden.label('hidden'),
    ).select_from(Event).join(Camera,Camera.id==Event.camera_id).join(Roi,Roi.id==Event.roi_id).outerjoin(
        EventEvidence,EventEvidence.event_id==Event.id)
    behavior = select(
        literal('behavior_occurrence',Text).label('subject_type'), BehaviorOccurrence.occurrence_id.label('subject_id'),
        cast(null(),PgUUID).label('event_id'), BehaviorOccurrence.occurrence_id, Camera.public_id.label('camera_id'),
        Camera.name.label('camera_name'), Roi.public_id.label('roi_id'), Roi.name.label('roi_name'),
        BehaviorOccurrence.camera_session_id, cast(null(),Text).label('canonical_track_id'),
        BehaviorOccurrence.kind, cast(null(),Text).label('object_class'),
        func.coalesce(BehaviorOccurrence.details['person_track_ids'],cast(literal('[]'),JSONB)).label('person_track_ids'),
        BehaviorOccurrence.details['vehicle_track_id'].astext.label('vehicle_track_id'),
        BehaviorOccurrence.details['group_id'].astext.label('group_id'),
        BehaviorOccurrence.started_at, BehaviorOccurrence.last_observed_at, BehaviorOccurrence.ended_at,
        BehaviorOccurrence.present_since, BehaviorOccurrence.observed_duration_ms, BehaviorOccurrence.status,
        BehaviorOccurrence.handling_status, BehaviorOccurrence.handled_at, BehaviorOccurrence.risk_level,
        BehaviorOccurrence.snapshot_path.is_not(None).label('has_snapshot'),
        BehaviorOccurrence.clip_path.is_not(None).label('has_clip'), cast(null(),BigInteger).label('revision'),
        literal(False,Boolean).label('hidden'),
    ).select_from(BehaviorOccurrence).join(Camera,Camera.id==BehaviorOccurrence.camera_id).outerjoin(
        Roi,Roi.id==BehaviorOccurrence.roi_id)
    return union_all(security,behavior).subquery('individual_alerts')


def filtered_scope(filters: AlertFilters):
    records = alert_union()
    conditions = []
    if filters.source != 'all':
        conditions.append(records.c.subject_type==filters.source)
    for name in ('camera_id','roi_id','kind','status','handling_status','risk_level','camera_session_id'):
        value = getattr(filters,name)
        if value is not None:
            conditions.append(records.c[name]==value)
    if filters.from_time is not None:
        conditions.append(records.c.started_at>=filters.from_time)
    if filters.to_time is not None:
        conditions.append(records.c.started_at<filters.to_time)
    if not filters.include_hidden:
        conditions.append(records.c.hidden.is_(False))
    return select(records).where(*conditions).cte('alert_scope')


def chip_conditions(scope, now):
    start, end = day_bounds(now)
    pending = scope.c.handling_status.in_(('new','acknowledged'))
    return {'pending':pending,'high':and_(pending,scope.c.risk_level.in_(('HIGH','CRITICAL'))),
            'today':and_(scope.c.started_at>=start,scope.c.started_at<end),
            'closed':scope.c.handling_status.in_(('resolved','dismissed','false_alarm')), 'all':literal(True)}


def cursor_scope(filters: AlertFilters, now: datetime) -> str:
    data = filters.model_dump(mode='json')
    if filters.chip=='today':
        data['today_start']=day_bounds(now)[0].isoformat()
    return json.dumps({'version':'alerts-3.0.0',**data},sort_keys=True,separators=(',',':'))


def after_condition(request: Request, cursor: str, filters: AlertFilters, now: datetime, scope):
    value = cursor_decode(request,cursor,cursor_scope(filters,now))
    try:
        if not isinstance(value,list) or len(value)!=3 or any(not isinstance(item,str) for item in value):
            raise ValueError('after')
        at = datetime.fromisoformat(value[0])
        if at.utcoffset() is None or value[1] not in ('security_event','behavior_occurrence'):
            raise ValueError('after')
        identifier = UUID(value[2])
    except (ValueError,TypeError):
        raise HTTPException(409,'Cursor không còn hợp lệ; tải lại danh sách') from None
    return or_(scope.c.started_at<at,
        and_(scope.c.started_at==at,scope.c.subject_type>value[1]),
        and_(scope.c.started_at==at,scope.c.subject_type==value[1],scope.c.subject_id<identifier))


@router.get('',response_model=AlertPage)
def list_alerts(request: Request, session: DatabaseSession, current_user: CurrentUser, filters: Filters,
                limit: int = Query(default=50,ge=1,le=100),
                cursor: str | None = Query(default=None,max_length=4096)):
    now = datetime.now(UTC)
    scope = filtered_scope(filters)
    query = select(scope).where(chip_conditions(scope,now)[filters.chip])
    if cursor:
        query = query.where(after_condition(request,cursor,filters,now,scope))
    rows = session.execute(query.order_by(scope.c.started_at.desc(),scope.c.subject_type.asc(),scope.c.subject_id.desc())
                           .limit(limit+1)).mappings().all()
    items = [AlertItem.model_validate(row) for row in rows[:limit]]
    next_cursor = None
    if len(rows)>limit:
        last = items[-1]
        next_cursor=cursor_encode(request,{'scope':cursor_scope(filters,now),
                                          'after':[last.started_at.isoformat(),last.subject_type,str(last.subject_id)]})
    return AlertPage(items=items,next_cursor=next_cursor,as_of=now)


@router.get('/counts',response_model=AlertCounts)
def count_alerts(session: DatabaseSession, current_user: CurrentUser, filters: Filters):
    now = datetime.now(UTC)
    scope = filtered_scope(filters)
    chips = chip_conditions(scope,now)
    policy = grouping_policy(session)
    fresh = and_(scope.c.status=='active',scope.c.last_observed_at<=now,
                 scope.c.last_observed_at>=now-timedelta(seconds=policy['active_freshness_seconds']))
    top = select(scope).where(fresh).order_by(severity_rank(scope.c.risk_level).desc(),
        scope.c.last_observed_at.desc(),scope.c.subject_type.asc(),scope.c.subject_id.desc()).limit(1).subquery('top_alert')
    top_json = select(func.row_to_json(top.table_valued())).scalar_subquery()
    # Counts and the priority record share one PostgreSQL statement/snapshot.
    query = select(*[func.count().filter(chips[name]).label(name) for name in ('pending','high','today','closed','all')],
                   func.count().filter(fresh).label('ongoing'),top_json.label('top_ongoing_alert')).select_from(scope)
    data = dict(session.execute(query).mappings().one())
    start,end = day_bounds(now)
    return AlertCounts(**data,as_of=now,today_start=start,today_end=end)
