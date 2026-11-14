from sqlalchemy.orm import Session
from datetime import time
from app.models.care_reminder import CareReminder


class CareReminderRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
            self,
            patient_id: int,
            created_by_id: int | None,
            title: str,
            details: str | None,
            time_of_day: time,
            repeat_days: list[int],
            requires_confirmation: bool,
            alert_if_missed: bool,
            alert_after_minutes: int,
        ) -> CareReminder:
        reminder = CareReminder(
            patient_id=patient_id,
            created_by_id=created_by_id,
            title=title,
            details=details,
            time_of_day=time_of_day,
            repeat_days=",".join(str(d) for d in sorted(set(repeat_days))),
            requires_confirmation=requires_confirmation,
            alert_if_missed=alert_if_missed,
            alert_after_minutes=alert_after_minutes,
            is_active=True,
        )
        self.db.add(reminder)
        self.db.commit()
        self.db.refresh(reminder)
        return reminder

    def get(self, reminder_id: int) -> CareReminder | None:
        return self.db.query(CareReminder).filter_by(id=reminder_id).first()

    def list_active_by_patient(self, patient_id: int) -> list[CareReminder]:
        return (
            self.db.query(CareReminder)
            .filter_by(patient_id=patient_id, is_active=True)
            .order_by(CareReminder.time_of_day.asc(), CareReminder.id.asc())
            .all()
        )

    def deactivate(self, reminder: CareReminder) -> CareReminder:
        reminder.is_active = False
        self.db.commit()
        self.db.refresh(reminder)
        return reminder

    def set_audio_file(self, reminder: CareReminder, audio_file_id: int | None) -> CareReminder:
        reminder.audio_file_id = audio_file_id
        self.db.commit()
        self.db.refresh(reminder)
        return reminder
