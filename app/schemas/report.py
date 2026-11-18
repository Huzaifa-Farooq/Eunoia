from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel


class ReportPeriod(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class ReportEvent(BaseModel):
    id: int
    content: str
    event_start: datetime
    status: str  # not_started / in_progress / completed


class ReportReminder(BaseModel):
    reminder_id: int
    title: str
    scheduled_for: datetime
    result: str  # completed / missed / pending


class EventTotals(BaseModel):
    total: int = 0
    completed: int = 0
    in_progress: int = 0
    not_started: int = 0


class ReminderTotals(BaseModel):
    total: int = 0
    completed: int = 0
    missed: int = 0
    pending: int = 0


class ReportDay(BaseModel):
    day: date
    events_total: int = 0
    events_completed: int = 0
    reminders_total: int = 0
    reminders_completed: int = 0


class ReportResponse(BaseModel):
    period: ReportPeriod
    start_date: date
    end_date: date
    events: EventTotals
    reminders: ReminderTotals
    days: list[ReportDay]
    event_items: list[ReportEvent]
    reminder_items: list[ReportReminder]
