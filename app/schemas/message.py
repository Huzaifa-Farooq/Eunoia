from pydantic import BaseModel, ConfigDict
from datetime import datetime
from enum import Enum

from app.schemas.status import ItemStatus


class AuthorType(str, Enum):
    USER = "user"
    AGENT = "agent"


class MessageOperation(str, Enum):
    MEMORIZE = "memorize"
    RECALL = "recall"
    SUMMARIZE = "summarize"


class MessageCreateRequest(BaseModel):
    conversation_id: int
    content: str
    operation: MessageOperation

    model_config = ConfigDict(from_attributes=True)


class MessageEmbeddingResponse(BaseModel):
    message_id: int

    model_config = ConfigDict(from_attributes=True)


class ReferencedMemoryResponse(BaseModel):
    """A memory used in a recall/summary answer, with its status."""

    id: int
    content: str
    status: str = "not_started"
    event_date: datetime | None = None
    is_past_event: bool = False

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
    action_date_start: datetime | None = None
    action_date_end: datetime | None = None
    action_date_source: str | None = None
    added_by_user_id: int | None = None
    intent: str | None = None
    status: str = "not_started"
    event_date: datetime | None = None
    is_past_event: bool = False
    referenced_memories: list[ReferencedMemoryResponse] = []

    model_config = ConfigDict(from_attributes=True)


class MessageStatusRequest(BaseModel):
    message_id: int
    status: ItemStatus


class DeleteMessageRequest(BaseModel):
    message_id: int
    conversation_id: int

    model_config = ConfigDict(from_attributes=True)
