from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.deps import get_current_user, verify_conversation_access, verify_conversation_access
from app.schemas.memory import ForgetMemoryRequest
from app.services.message_service import MessageService
from app.services.conversation_service import ConversationService
from app.models.user import User


router = APIRouter(prefix="/memory", tags=["memory"])


@router.post("/forget", response_model=dict)
def forget_memory(
	payload: ForgetMemoryRequest,
	db: Session = Depends(get_db),
	user: User = Depends(get_current_user),
	_ = Depends(verify_conversation_access)
    ):
	convo_service = ConversationService(db)
	if not convo_service.user_has_access_to_conversation(user.id, payload.conversation_id):
		raise HTTPException(status_code=403, detail="Access to this conversation is forbidden")

	service = MessageService(db)
	deleted = service.delete_message(
		message_id=payload.message_id,
		conversation_id=payload.conversation_id,
	)
	if not deleted:
		raise HTTPException(status_code=404, detail="Memory not found")

	return {"success": True, "detail": "Memory forgotten successfully"}
