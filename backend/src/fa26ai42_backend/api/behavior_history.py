"""Read original handling audits and channel deliveries for one behavior."""
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

from fa26ai42_backend.api.dependencies import CurrentUser, DatabaseSession
from fa26ai42_backend.delivery_history import SubjectDeliveryPage, list_subject_deliveries
from fa26ai42_backend.models import BehaviorHandlingTransition, BehaviorOccurrence, User
from fa26ai42_backend.schemas import EventHandlingTransitionResponse

router=APIRouter(prefix='/behavior-occurrences',tags=['Hành vi'])


@router.get('/{occurrence_id}/deliveries',response_model=SubjectDeliveryPage)
def behavior_deliveries(occurrence_id:UUID,request:Request,session:DatabaseSession,current_user:CurrentUser,
                        limit:int=Query(default=50,ge=1,le=200),
                        cursor:str|None=Query(default=None,max_length=4096)):
    return list_subject_deliveries(request,session,occurrence_id=occurrence_id,limit=limit,cursor=cursor)


@router.get('/{occurrence_id}/handling-transitions',response_model=list[EventHandlingTransitionResponse])
def behavior_handling_history(occurrence_id:UUID,session:DatabaseSession,current_user:CurrentUser):
    key=session.scalar(select(BehaviorOccurrence.id).where(BehaviorOccurrence.occurrence_id==occurrence_id))
    if key is None:
        raise HTTPException(404,'Không tìm thấy lượt hành vi')
    rows=session.execute(select(BehaviorHandlingTransition,User.public_id)
        .join(User,User.id==BehaviorHandlingTransition.actor_user_id)
        .where(BehaviorHandlingTransition.occurrence_id==key)
        .order_by(BehaviorHandlingTransition.created_at,BehaviorHandlingTransition.id))
    return [EventHandlingTransitionResponse(from_status=row.from_status,to_status=row.to_status,
        handled_by_user_public_id=actor,note=row.note,occurred_at=row.created_at) for row,actor in rows]
