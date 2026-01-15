from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.services.conversation_service import ConversationService
from fastapi import Request
from app.schemas.message import MessageCreateRequest, MessageResponse

router = APIRouter(prefix="/conversations", tags=["conversations"])

@router.get("/")
def list_conversations(
    db: Session = Depends(get_db),
):
    current_user_id = 3
    service = ConversationService(db)
    conversations = service.list_conversations(user_id=current_user_id)
    print(conversations)
    print(conversations[0].messages)
    return conversations


@router.post("/create")
async def start_conversation(
    user_id: int,
    db: Session = Depends(get_db),
):
    if not user_id:
        return {"error": "User ID is required"}

    service = ConversationService(db)
    conversation = service.start_conversation(user_id=user_id)
    return conversation


# @router.get("/{conversation_id}", response_model=ConversationResponse)
# def get_conversation(conversation_id: int, db: Session = Depends(get_db)):
#     service = ConversationService(db)
#     return service.get_conversation(conversation_id)
