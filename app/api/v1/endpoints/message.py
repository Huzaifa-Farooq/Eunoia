from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.message_service import MessageService
from app.services.conversation_service import ConversationService
from app.schemas.message import DeleteMessageRequest, MessageCreateRequest, MessageResponse
from app.api.deps import get_current_user, verify_conversation_access
from app.models.user import User


router = APIRouter(
    prefix="/messages", 
    tags=["messages"]
    )


@router.post("/create", response_model=MessageResponse)
async def send_message(
    payload: MessageCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    service = MessageService(db)
    agent_reply = service.send_message(
        conversation_id=payload.conversation_id,
        user_text=payload.content,
    )
    return MessageResponse.model_validate(agent_reply)


@router.get("/{conversation_id}", response_model=list[MessageResponse])
def get_messages(
    conversation_id: int,
    limit: int = 10,
    offset: int = 0,
    db: Session = Depends(get_db),
    # ensure that the user has access to the conversation
    _ = Depends(verify_conversation_access)
):
    service = MessageService(db)
    messages = service.get_messages(
        conversation_id=conversation_id,
        limit=limit,
        offset=offset,
    )
    return [MessageResponse.model_validate(msg) for msg in messages]


@router.post('/delete', response_model=dict)
async def delete_message(
    payload: DeleteMessageRequest,
    db: Session = Depends(get_db),
    # ensure that the user has access to the conversation
    _ = Depends(verify_conversation_access)
):
    service = MessageService(db)
    success = service.delete_message(
        message_id=payload.message_id,
        conversation_id=payload.conversation_id,
    )
    return {"success": success}
