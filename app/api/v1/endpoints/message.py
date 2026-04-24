from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import Optional

from app.db.session import get_db
from app.services.message_service import MessageService
from app.services.conversation_service import ConversationService
from app.schemas.message import DeleteMessageRequest, MessageCreateRequest, MessageResponse
from app.api.deps import get_current_user, verify_conversation_access
from app.models.user import User


router = APIRouter(
    prefix="/messages", 
    tags=["messages"],
    )


@router.post("/create", response_model=MessageResponse)
async def send_message(
    conversation_id: int = Form(...),
    content: Optional[str] = Form(None),
    audio: Optional[UploadFile] = File(None),

    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    convo_service = ConversationService(db)
    if not convo_service.user_has_access_to_conversation(user.id, conversation_id):
        raise HTTPException(status_code=403, detail="Access to this conversation is forbidden")

    service = MessageService(db)
    agent_reply = service.send_message(
        user_id=user.id,
        conversation_id=conversation_id,
        user_text=content,
        audio_file=audio
    )
    return agent_reply


@router.get("/", response_model=list[MessageResponse])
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
    return messages


@router.post('/delete', response_model=dict)
async def delete_message(
    payload: DeleteMessageRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _ = Depends(verify_conversation_access)
):
    service = MessageService(db)
    success = service.delete_message(
        message_id=payload.message_id,
        conversation_id=payload.conversation_id,
    )
    return {"success": success}
