from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.message import AuthorType, Message
from app.schemas.reminder import OccurrenceStatus
from app.schemas.report import (
    EventTotals,
    ReminderTotals,
    ReportDay,
    ReportEvent,
    ReportPeriod,
    ReportReminder,
    ReportResponse,
)
from app.services.reminder_service import ReminderService


def period_range(period: ReportPeriod, offset: int, today: date) -> tuple[date, date]:
    """First and last day of the period; offset -1 is the one before the current one."""
    if period == ReportPeriod.DAILY:
        day = today + timedelta(days=offset)
        return day, day
    if period == ReportPeriod.WEEKLY:
        start = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
        return start, start + timedelta(days=6)
    month_index = today.year * 12 + (today.month - 1) + offset
    year, month = divmod(month_index, 12)
    start = date(year, month + 1, 1)
    next_index = month_index + 1
    next_start = date(next_index // 12, next_index % 12 + 1, 1)
    return start, next_start - timedelta(days=1)


class ReportService:
    def __init__(self, db: Session):
        self.db = db
        self.reminders = ReminderService(db)

    def build(
            self,
            patient_id: int,
            period: ReportPeriod,
            offset: int = 0,
            reminders_created_by_id: int | None = None,
        ) -> ReportResponse:
        """With `reminders_created_by_id` (a caretaker), only that caretaker's reminders and the
        memories/events they added are counted."""
        now = datetime.now()
        start, end = period_range(period, offset, now.date())
        days = {start + timedelta(days=i): ReportDay(day=start + timedelta(days=i)) for i in range((end - start).days + 1)}

        # ── events: memories with a real date inside the period
        query = (
            self.db.query(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .filter(
                Conversation.user_id == patient_id,
                Message.author_type == AuthorType.USER,
                Message.action_date_source == "extracted",
                Message.action_date_start >= datetime.combine(start, time.min),
                Message.action_date_start <= datetime.combine(end, time.max),
            )
        )
        if reminders_created_by_id is not None:
            query = query.filter(Message.added_by_user_id == reminders_created_by_id)
        rows = query.order_by(Message.action_date_start.asc(), Message.id.asc()).all()
        event_totals = EventTotals()
        event_items: list[ReportEvent] = []
        for m in rows:
            status = m.status or "not_started"
            event_totals.total += 1
            setattr(event_totals, status, getattr(event_totals, status, 0) + 1)
            day = days.get(m.action_date_start.date())
            if day:
                day.events_total += 1
                day.events_completed += status == "completed"
            event_items.append(
                ReportEvent(id=m.id, content=m.content, event_start=m.action_date_start, status=status)
            )

        # ── reminders: every scheduled occurrence up to today
        reminder_totals = ReminderTotals()
        reminder_items: list[ReportReminder] = []
        for day_date, day in days.items():
            if day_date > now.date():
                continue
            for occ in self.reminders.day_schedule(patient_id, day_date, created_by_id=reminders_created_by_id):
                if occ.status == OccurrenceStatus.DONE:
                    result = "completed"
                elif occ.status == OccurrenceStatus.MISSED or day_date < now.date():
                    result = "missed"
                else:
                    result = "pending"
                reminder_totals.total += 1
                setattr(reminder_totals, result, getattr(reminder_totals, result) + 1)
                day.reminders_total += 1
                day.reminders_completed += result == "completed"
                reminder_items.append(
                    ReportReminder(
                        reminder_id=occ.reminder_id,
                        title=occ.title,
                        scheduled_for=occ.scheduled_for,
                        result=result,
                    )
                )

        return ReportResponse(
            period=period,
            start_date=start,
            end_date=end,
            events=event_totals,
            reminders=reminder_totals,
            days=list(days.values()),
            event_items=event_items,
            reminder_items=reminder_items,
        )
