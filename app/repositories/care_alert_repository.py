from sqlalchemy.orm import Session
from datetime import datetime
from sqlalchemy import or_
from app.models.care_alert import CareAlert, CareAlertType
from app.models.care_reminder import CareReminder


class CareAlertRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
            self,
            patient_id: int,
            alert_type: CareAlertType,
            message: str,
            reminder_id: int | None = None,
            scheduled_for: datetime | None = None,
        ) -> CareAlert:
        alert = CareAlert(
            patient_id=patient_id,
            alert_type=alert_type,
            message=message,
            reminder_id=reminder_id,
            scheduled_for=scheduled_for,
        )
        self.db.add(alert)
        self.db.commit()
        self.db.refresh(alert)
        return alert

    def get(self, alert_id: int) -> CareAlert | None:
        return self.db.query(CareAlert).filter_by(id=alert_id).first()

    def exists_for_occurrence(self, reminder_id: int, scheduled_for: datetime) -> bool:
        return (
            self.db.query(CareAlert)
            .filter_by(
                reminder_id=reminder_id,
                scheduled_for=scheduled_for,
                alert_type=CareAlertType.MISSED_REMINDER,
            )
            .first()
            is not None
        )

    def _for_patient(self, patient_id: int, caretaker_id: int | None):
        """A patient's alerts. With `caretaker_id`, missed-reminder alerts are limited to
        reminders that caretaker created; help requests are always included."""
        query = self.db.query(CareAlert).filter(CareAlert.patient_id == patient_id)
        if caretaker_id is not None:
            query = query.outerjoin(CareReminder, CareReminder.id == CareAlert.reminder_id).filter(
                or_(CareAlert.alert_type != CareAlertType.MISSED_REMINDER, CareReminder.created_by_id == caretaker_id)
            )
        return query

    def list_by_patient(
            self,
            patient_id: int,
            only_open: bool = False,
            limit: int = 50,
            offset: int = 0,
            caretaker_id: int | None = None,
        ) -> list[CareAlert]:
        query = self._for_patient(patient_id, caretaker_id)
        if only_open:
            query = query.filter(CareAlert.handled_at.is_(None))
        return query.order_by(CareAlert.created_at.desc(), CareAlert.id.desc()).offset(offset).limit(limit).all()

    def count_open(self, patient_id: int, caretaker_id: int | None = None) -> int:
        return self._for_patient(patient_id, caretaker_id).filter(CareAlert.handled_at.is_(None)).count()

    def mark_handled(self, alert: CareAlert, handled_by_id: int) -> CareAlert:
        alert.handled_at = datetime.utcnow()
        alert.handled_by_id = handled_by_id
        self.db.commit()
        self.db.refresh(alert)
        return alert
