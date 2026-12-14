from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from typing import Optional

from app.db.session import get_db
from app.services.message_service import MessageService
from app.services.conversation_service import ConversationService
from app.schemas.message import DeleteMessageRequest, MessageResponse, MessageStatusRequest
from app.models.message import Message
from app.models.conversation import Conversation
from app.services.care_service import CareService
from app.api.deps import get_current_user, verify_conversation_access
from app.models.user import User


router = APIRouter(
    prefix="/messages", 
    tags=["messages"],
    )


@router.post("/create", response_model=MessageResponse)
def send_message(
    conversation_id: int = Form(...),
    operation: str = Form(...),
    content: Optional[str] = Form(None),
    audio: Optional[UploadFile] = File(None),

    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    print("sdfdsfsdfsd")
    convo_service = ConversationService(db)
    if not convo_service.user_has_access_to_conversation(user.id, conversation_id):
        print("No access to convo")
        raise HTTPException(status_code=403, detail="Access to this conversation is forbidden")

    print("sdfdsfsdfsd2")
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
    # get_audio_path raises 404 (no message / no audio) or 403 (someone else's message)
    audio_path = MessageService(db).get_audio_path(message_id, user.id)
    return FileResponse(audio_path, media_type="audio/wav")


@router.post("/status", response_model=MessageResponse)
def update_message_status(
    payload: MessageStatusRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Mark a memory or event not started, in progress or completed (owner or linked caretaker)."""
    message = db.get(Message, payload.message_id)
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found")
    convo = db.get(Conversation, message.conversation_id)
    if convo is None or not CareService(db).can_manage_patient(user, convo.user_id):
        raise HTTPException(status_code=403, detail="Access to this memory is forbidden")
    if convo.user_id != user.id and message.added_by_user_id != user.id:
        # caretakers only reach the memories they added for the patient
        raise HTTPException(status_code=403, detail="Access to this memory is forbidden")
    message.status = payload.status.value
    db.commit()
    db.refresh(message)
    return message
