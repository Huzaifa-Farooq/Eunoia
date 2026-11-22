from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.report import ReportPeriod, ReportResponse
from app.services.care_service import CareService
from app.services.report_service import ReportService


router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/", response_model=ReportResponse)
def get_report(
    period: ReportPeriod = ReportPeriod.DAILY,
    offset: int = Query(0, le=0, ge=-120),
    patient_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Completed vs not for events and reminders in a day, week or month.
    offset 0 is the current period, -1 the previous one. Patients omit patient_id and see all
    their reminders; a caretaker sees only the reminders they created for the patient."""
    patient_id = patient_id or user.id
    if not CareService(db).can_manage_patient(user, patient_id):
        raise HTTPException(status_code=403, detail="You cannot see reports for this person")
    created_by_id = None if patient_id == user.id else user.id
    return ReportService(db).build(patient_id, period, offset, reminders_created_by_id=created_by_id)
