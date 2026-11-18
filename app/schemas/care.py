from pydantic import BaseModel, Field
from datetime import datetime

from app.schemas.alert import AlertResponse
from app.schemas.reminder import ReminderOccurrenceResponse
from app.schemas.timeline import TimelineMemoryResponse


class LinkCodeResponse(BaseModel):
    code: str
    expires_at: datetime


class LinkWithCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=6)
    relationship_type: str | None = Field(default=None, max_length=50)


class CreatePatientRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6, max_length=128)
    relationship_type: str | None = Field(default=None, max_length=50)


class CareLinkResponse(BaseModel):
    """The other person in a care link (a patient for caretakers, a caretaker for patients)."""

    link_id: int
    user_id: int
    name: str | None
    role: str
    relationship_type: str | None
    linked_at: datetime


class CreatePatientResponse(BaseModel):
    patient: CareLinkResponse
    join_code: LinkCodeResponse


class RemoveLinkRequest(BaseModel):
    link_id: int


class AddPatientMemoryRequest(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class HelpRequestResponse(BaseModel):
    alert: AlertResponse
    caretakers: list[CareLinkResponse]


class PatientOverviewResponse(BaseModel):
    patient_id: int
    name: str | None
    relationship_type: str | None
    last_active_at: datetime | None
    reminders_total: int
    reminders_done: int
    today_reminders: list[ReminderOccurrenceResponse]
    open_alerts: int
    latest_alerts: list[AlertResponse]
    recent_memories: list[TimelineMemoryResponse]
