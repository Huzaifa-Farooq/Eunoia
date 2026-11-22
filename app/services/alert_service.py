from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.core.logging import get_logger

from app.repositories.care_alert_repository import CareAlertRepository
from app.repositories.care_link_repository import CareLinkRepository

from app.services.reminder_service import ReminderService

from app.models.care_alert import CareAlert, CareAlertType
from app.models.care_link import CareLink
from app.models.user import User


logger = get_logger(__name__)


class AlertService:
    def __init__(self, db: Session):
        self.alert_repo = CareAlertRepository(db)
        self.link_repo = CareLinkRepository(db)
        self.reminder_service = ReminderService(db)

    def request_help(self, patient: User) -> tuple[CareAlert, list[CareLink]]:
        """Patient pressed "I need help". Returns the alert and who to call."""
        alert = self.alert_repo.create(
            patient_id=patient.id,
            alert_type=CareAlertType.HELP_REQUESTED,
            message=f"{patient.name or 'Your patient'} pressed the help button",
        )
        caretakers = self.link_repo.list_active_by_patient(patient.id)
        logger.info("Help requested patient_id={} caretakers={}", patient.id, len(caretakers))
        return alert, caretakers

    def list_alerts(
            self,
            patient_id: int,
            only_open: bool = False,
            limit: int = 50,
            offset: int = 0,
            caretaker_id: int | None = None,
        ) -> list[CareAlert]:
        """With `caretaker_id`, missed-reminder alerts only cover reminders that caretaker created."""
        self.reminder_service.check_missed(patient_id)
        return self.alert_repo.list_by_patient(
            patient_id, only_open=only_open, limit=limit, offset=offset, caretaker_id=caretaker_id
        )

    def count_open(self, patient_id: int, caretaker_id: int | None = None) -> int:
        return self.alert_repo.count_open(patient_id, caretaker_id)

    def get_alert(self, alert_id: int) -> CareAlert:
        alert = self.alert_repo.get(alert_id)
        if not alert:
            raise HTTPException(status_code=404, detail="Alert not found")
        return alert

    def handle_alert(self, alert: CareAlert, handled_by: User) -> CareAlert:
        if alert.handled_at:
            return alert
        return self.alert_repo.mark_handled(alert, handled_by.id)
