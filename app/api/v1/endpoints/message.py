from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.services.message_service import MessageService
from fastapi import Request
from app.schemas.message import MessageCreateRequest, MessageResponse

router = APIRouter(prefix="/messages", tags=["conversations"])

@router.post("/create", response_model=MessageResponse)
async def send_message(
    payload: MessageCreateRequest,
    db: Session = Depends(get_db),
):
    service = MessageService(db)
    agent_reply = service.send_message(
        conversation_id=payload.conversation_id,
        user_text=payload.content,
    )
    return MessageResponse.model_validate(agent_reply)



@router.get("/{conversation_id}/messages", response_model=list[MessageResponse])
def get_messages(
    conversation_id: int,
    limit: int = 10,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    service = MessageService(db)
    messages = service.get_messages(
        conversation_id=conversation_id,
        limit=limit,
        offset=offset,
    )
    return [MessageResponse.model_validate(msg) for msg in messages]
