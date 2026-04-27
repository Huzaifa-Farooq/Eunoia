from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from typing import Optional

from app.db.session import get_db
from app.services.message_service import MessageService
from app.services.conversation_service import ConversationService
from app.schemas.message import DeleteMessageRequest, MessageResponse
from app.api.deps import get_current_user, verify_conversation_access
from app.models.user import User


router = APIRouter(
    prefix="/messages", 
    tags=["messages"],
    )


@router.post("/create", response_model=MessageResponse)
async def send_message(
    conversation_id: int = Form(...),
    operation: str = Form(...),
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
        operation=operation,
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
):
    convo_service = ConversationService(db)
    if not convo_service.user_has_access_to_conversation(user.id, payload.conversation_id):
        raise HTTPException(status_code=403, detail="Access to this conversation is forbidden")

    service = MessageService(db)
    success = service.delete_message(
        message_id=payload.message_id,
        conversation_id=payload.conversation_id,
    )

    if not success:
        raise HTTPException(status_code=404, detail="Message not found")

    return {"success": success}


@router.get("/{message_id}/audio")
def get_audio_file(
    message_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Serve audio file from a message with access control validation."""
    service = MessageService(db)
    try:
        audio_path = service.get_audio_path(message_id, user.id)
        if not audio_path:
            raise HTTPException(status_code=404, detail="Audio file not found")
        return FileResponse(audio_path, media_type="audio/wav")
    except Exception as e:
        raise HTTPException(
            status_code=403,
            detail="Access denied or audio file not found"
        )
