from pydantic import BaseModel, ConfigDict, Field

from app.models.message import AuthorType


class DateRangeFilter(BaseModel):
    date_from: str | None = None
    date_to: str | None = None

    model_config = ConfigDict(from_attributes=True)


class MemoryQueryFilters(BaseModel):
    user_id: int | None = None
    conversation_id: int | None = None
    author_type: AuthorType | None = None
    intent: str | None = None
    min_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    labels: str | None = None
    created_date_range: DateRangeFilter | None = None
    action_date_range: DateRangeFilter | None = None
    excluded_message_ids: list[int] = Field(default_factory=list)
    excluded_conversation_ids: list[int] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class ForgetMemoryRequest(BaseModel):
    conversation_id: int
    message_id: int

    model_config = ConfigDict(from_attributes=True)
