from pydantic import BaseModel, ConfigDict
from datetime import datetime


class AlertResponse(BaseModel):
    id: int
    patient_id: int
    alert_type: str
    message: str
    reminder_id: int | None = None
    scheduled_for: datetime | None = None
    created_at: datetime
    handled_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class HandleAlertRequest(BaseModel):
    alert_id: int
