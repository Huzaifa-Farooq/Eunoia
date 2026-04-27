from datetime import datetime

from pydantic import BaseModel, ConfigDict


class TimelineMemoryResponse(BaseModel):
    id: int
    conversation_id: int
    content: str
    created_at: datetime
    is_audio: bool
    tags: list[str]

    model_config = ConfigDict(from_attributes=True)
