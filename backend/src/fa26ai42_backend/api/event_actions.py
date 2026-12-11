"""Audited visibility mutation for one original security event."""
from datetime import UTC, datetime, timedelta
import re
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request, Response
from sqlalchemy import select

from fa26ai42_backend.api.dependencies import AdminUser, DatabaseSession
from fa26ai42_backend.event_groups import grouping_policy, lock_event
from fa26ai42_backend.event_realtime import EventUpdatePublishError
from fa26ai42_backend.models import Event

router=APIRouter(prefix='/events',tags=['Sự kiện'])


@router.delete('/{event_id}',status_code=204,response_class=Response,
               responses={401:{'description':'Cần đăng nhập'},403:{'description':'Cần quản trị viên'},
                          404:{'description':'Không có sự kiện'},409:{'description':'Sự kiện đã đổi hoặc chưa thể ẩn'},
                          422:{'description':'Precondition không hợp lệ'},428:{'description':'Thiếu If-Match'}})
def delete_event(event_id:UUID,request:Request,session:DatabaseSession,admin:AdminUser,
                 if_match:str|None=Header(default=None,alias='If-Match',max_length=32)) -> Response:
    if if_match is None:
        raise HTTPException(428,'Cần If-Match revision của sự kiện trước khi ẩn')
    matched=re.fullmatch(r'"([1-9][0-9]{0,18})"',if_match)
    if matched is None:
        raise HTTPException(422,'If-Match phải là revision nguyên dương trong dấu ngoặc kép')
    reference=session.scalar(select(Event).where(Event.event_id==event_id))
    if reference is None:
        raise HTTPException(404,'Không tìm thấy sự kiện')
    lock_event(session,reference)
    event=session.scalar(select(Event).where(Event.event_id==event_id).with_for_update()
                         .execution_options(populate_existing=True))
    if event.deleted_at is not None:
        return Response(status_code=204)
    now=datetime.now(UTC)
    freshness=timedelta(seconds=grouping_policy(session)['active_freshness_seconds'])
    fresh=event.status=='active' and now-freshness<=event.last_observed_at<=now
    if event.revision!=int(matched[1]) or event.handling_status not in ('resolved','dismissed','false_alarm') or fresh:
        raise HTTPException(409,'Sự kiện đã thay đổi, chưa xử lý xong hoặc còn đang diễn ra. Hãy tải lại.')
    event.deleted_at=now
    event.deleted_by_user_id=admin.id
    event.revision+=1
    session.commit()
    try:
        request.app.state.event_update_broker.publish(event_id)
    except EventUpdatePublishError:
        # REST reconcile observes the committed tombstone when Redis recovers.
        pass
    return Response(status_code=204)
