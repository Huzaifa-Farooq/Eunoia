from sqlalchemy.orm import Session
from datetime import datetime
from app.models.care_alert import CareAlert, CareAlertType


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

    def list_by_patient(self, patient_id: int, only_open: bool = False, limit: int = 50, offset: int = 0) -> list[CareAlert]:
        query = self.db.query(CareAlert).filter(CareAlert.patient_id == patient_id)
        if only_open:
            query = query.filter(CareAlert.handled_at.is_(None))
        return query.order_by(CareAlert.created_at.desc(), CareAlert.id.desc()).offset(offset).limit(limit).all()

    def count_open(self, patient_id: int) -> int:
        return (
            self.db.query(CareAlert)
            .filter(CareAlert.patient_id == patient_id, CareAlert.handled_at.is_(None))
            .count()
        )

    def mark_handled(self, alert: CareAlert, handled_by_id: int) -> CareAlert:
        alert.handled_at = datetime.utcnow()
        alert.handled_by_id = handled_by_id
        self.db.commit()
        self.db.refresh(alert)
        return alert
