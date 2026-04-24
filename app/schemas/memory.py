from pydantic import BaseModel, ConfigDict


class ForgetMemoryRequest(BaseModel):
    conversation_id: int
    message_id: int

    model_config = ConfigDict(from_attributes=True)
