from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.schemas.timeline import TimelineMemoryResponse, UpcomingEventResponse
from app.services.conversation_service import ConversationService
from app.services.timeline_service import TimelineService
from datetime import date


router = APIRouter(prefix="/timeline", tags=["timeline"])


@router.get("/memories", response_model=list[TimelineMemoryResponse])
def list_timeline_memories(
    conversation_id: int,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
    user = Depends(get_current_user),
):
    convo_service = ConversationService(db)
    if not convo_service.user_has_access_to_conversation(user.id, conversation_id):
        raise HTTPException(status_code=403, detail="Access to this conversation is forbidden")

    service = TimelineService(db)
    timeline_memories = service.list_memories(
        user_id=user.id,
        conversation_id=conversation_id,
        limit=limit,
        offset=offset,
    )

    return timeline_memories


@router.get("/upcoming", response_model=list[UpcomingEventResponse])
def list_upcoming_events(
    conversation_id: int,
    date_from: date,
    date_to: date,
    limit: int = 200,
    db: Session = Depends(get_db),
    user = Depends(get_current_user),
):
    if date_to < date_from or (date_to - date_from).days > 60:
        raise HTTPException(status_code=400, detail="date range must be 0 to 60 days")

    convo_service = ConversationService(db)
    if not convo_service.user_has_access_to_conversation(user.id, conversation_id):
        raise HTTPException(status_code=403, detail="Access to this conversation is forbidden")

    return TimelineService(db).list_upcoming(
        user_id=user.id,
        conversation_id=conversation_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
    )
