from pydantic import BaseModel, ConfigDict
from datetime import datetime
from enum import Enum


class AuthorType(str, Enum):
    USER = "user"
    AGENT = "agent"


class MessageCreateRequest(BaseModel):
    conversation_id: int
    content: str

    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    content: str
    author_type: AuthorType
    created_at: datetime
    labels: str | None

    model_config = ConfigDict(from_attributes=True)


class DeleteMessageRequest(BaseModel):
    message_id: int
    conversation_id: int

    model_config = ConfigDict(from_attributes=True)
