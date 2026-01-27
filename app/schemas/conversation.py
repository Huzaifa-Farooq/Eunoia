from pydantic import BaseModel, ConfigDict
from datetime import datetime


class ConversationResponse(BaseModel):
    id: int
    user_id: int
    agent_id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DeleteConversationRequest(BaseModel):
    conversation_id: int

    model_config = ConfigDict(from_attributes=True)
