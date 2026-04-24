from fastapi import APIRouter, Depends
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.services.conversation_service import ConversationService
from fastapi import Request
from app.schemas.conversation import ConversationResponse, DeleteConversationRequest
from app.api.deps import verify_conversation_access, get_current_user

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("/")
def list_conversations(
    db: Session = Depends(get_db),
    user = Depends(get_current_user)
):
    service = ConversationService(db)
    conversations = service.list_conversations(user_id=user.id)
    return conversations


@router.post("/create")
async def start_conversation(
    user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = ConversationService(db)
    conversation = service.start_conversation(user_id=user.id)
    return conversation


@router.get("/{conversation_id}", response_model=ConversationResponse)
def get_conversation(
    conversation_id: int, 
    db: Session = Depends(get_db),
    _ = Depends(verify_conversation_access)
    ):
    service = ConversationService(db)
    conversation = service.get_by_id(conversation_id)
    return conversation


@router.post("/delete")
def delete_conversation(
    payload: DeleteConversationRequest,
    db: Session = Depends(get_db),
    user = Depends(get_current_user),
    _ = Depends(verify_conversation_access),
):
    service = ConversationService(db)
    service.delete_by_id(conversation_id=payload.conversation_id)
    return {"detail": "Conversation deleted successfully"}
