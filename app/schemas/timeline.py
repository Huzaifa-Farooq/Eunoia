from datetime import datetime, date

from pydantic import BaseModel, ConfigDict


class TimelineMemoryResponse(BaseModel):
    id: int
    conversation_id: int
    content: str
    created_at: datetime
    is_audio: bool
    tags: list[str]
    added_by_user_id: int | None = None
    status: str = "not_started"

    model_config = ConfigDict(from_attributes=True)


class UpcomingEventResponse(BaseModel):
    id: int
    conversation_id: int
    content: str
    event_start: datetime
    event_end: datetime | None = None
    is_range: bool
    is_audio: bool
    status: str = "not_started"

    model_config = ConfigDict(from_attributes=True)
