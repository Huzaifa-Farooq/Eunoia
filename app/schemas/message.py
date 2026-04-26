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


class MessageEmbeddingResponse(BaseModel):
    message_id: int

    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    content: str
    author_type: AuthorType
    message_type: str
    audio_file_id: int | None
    in_reply_to_message_id: int | None
    referenced_user_message_ids: list[int] | None = None
    embedding: MessageEmbeddingResponse | None = None
    created_at: datetime
    labels: str | None

    model_config = ConfigDict(from_attributes=True)


class DeleteMessageRequest(BaseModel):
    message_id: int
    conversation_id: int

    model_config = ConfigDict(from_attributes=True)
