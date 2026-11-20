from pydantic import BaseModel, ConfigDict, Field, field_validator
from datetime import datetime, time
from enum import Enum


class ReminderAction(str, Enum):
    TAKEN = "taken"
    SNOOZE = "snooze"


class OccurrenceStatus(str, Enum):
    UPCOMING = "upcoming"  # later today
    DUE = "due"            # time has come, waiting for the patient
    SNOOZED = "snoozed"
    DONE = "done"
    MISSED = "missed"


class ReminderCreateRequest(BaseModel):
    patient_id: int
    title: str = Field(min_length=1, max_length=200)
    details: str | None = Field(default=None, max_length=1000)
    time_of_day: time
    repeat_days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])
    requires_confirmation: bool = True
    alert_if_missed: bool = True
    alert_after_minutes: int = Field(default=30, ge=5, le=240)

    @field_validator("repeat_days")
    @classmethod
    def validate_repeat_days(cls, value: list[int]) -> list[int]:
        if not value:
            raise ValueError("choose at least one day")
        if any(day < 0 or day > 6 for day in value):
            raise ValueError("days must be 0 (Monday) to 6 (Sunday)")
        return sorted(set(value))


class ReminderResponse(BaseModel):
    id: int
    patient_id: int
    created_by_id: int | None
    title: str
    details: str | None
    time_of_day: time
    repeat_days: list[int]
    requires_confirmation: bool
    alert_if_missed: bool
    alert_after_minutes: int
    has_voice: bool
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReminderOccurrenceResponse(BaseModel):
    """One reminder on one day, e.g. "Blood pressure tablet, today 7:00 PM, missed"."""

    reminder_id: int
    title: str
    details: str | None
    scheduled_for: datetime
    status: OccurrenceStatus
    requires_confirmation: bool
    has_voice: bool
    created_by_name: str | None = None
    responded_at: datetime | None = None
    snoozed_until: datetime | None = None  # set while status is "snoozed"


class ReminderRespondRequest(BaseModel):
    scheduled_for: datetime
    action: ReminderAction


class DeleteReminderRequest(BaseModel):
    reminder_id: int
