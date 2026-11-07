from sqlalchemy.orm import Session
from datetime import datetime
from app.models.reminder_log import ReminderLog, ReminderLogStatus


class ReminderLogRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, reminder_id: int, scheduled_for: datetime) -> ReminderLog | None:
        return (
            self.db.query(ReminderLog)
            .filter_by(reminder_id=reminder_id, scheduled_for=scheduled_for)
            .first()
        )

    def list_for_reminders(self, reminder_ids: list[int], start: datetime, end: datetime) -> list[ReminderLog]:
        if not reminder_ids:
            return []
        return (
            self.db.query(ReminderLog)
            .filter(
                ReminderLog.reminder_id.in_(reminder_ids),
                ReminderLog.scheduled_for >= start,
                ReminderLog.scheduled_for <= end,
            )
            .all()
        )

    def save(
            self,
            reminder_id: int,
            scheduled_for: datetime,
            status: ReminderLogStatus,
            responded_at: datetime | None = None,
            snoozed_until: datetime | None = None,
        ) -> ReminderLog:
        """Creates the log for this occurrence, or updates it if one already exists."""
        log = self.get(reminder_id, scheduled_for)
        if log is None:
            log = ReminderLog(reminder_id=reminder_id, scheduled_for=scheduled_for)
            self.db.add(log)
        log.status = status
        log.responded_at = responded_at
        log.snoozed_until = snoozed_until
        self.db.commit()
        self.db.refresh(log)
        return log
