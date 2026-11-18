from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from datetime import date

from app.db.session import get_db
from app.api.deps import get_current_user
from app.models.user import User
from app.models.care_reminder import CareReminder
from app.services.care_service import CareService
from app.services.reminder_service import ReminderService
from app.schemas.status import StatusUpdateRequest
from app.schemas.reminder import (
    DeleteReminderRequest,
    ReminderCreateRequest,
    ReminderOccurrenceResponse,
    ReminderRespondRequest,
    ReminderResponse,
)


router = APIRouter(prefix="/reminders", tags=["reminders"])


def _to_response(reminder: CareReminder) -> ReminderResponse:
    return ReminderResponse(
        id=reminder.id,
        patient_id=reminder.patient_id,
        created_by_id=reminder.created_by_id,
        title=reminder.title,
        details=reminder.details,
        time_of_day=reminder.time_of_day,
        repeat_days=reminder.repeat_day_list,
        requires_confirmation=reminder.requires_confirmation,
        alert_if_missed=reminder.alert_if_missed,
        alert_after_minutes=reminder.alert_after_minutes,
        has_voice=reminder.has_voice,
        is_active=reminder.is_active,
        status=reminder.status or "not_started",
        created_at=reminder.created_at,
    )


def _check_access(db: Session, user: User, patient_id: int) -> None:
    if not CareService(db).can_manage_patient(user, patient_id):
        raise HTTPException(status_code=403, detail="You cannot manage reminders for this person")


@router.post("/create", response_model=ReminderResponse)
def create_reminder(
    payload: ReminderCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _check_access(db, user, payload.patient_id)
    reminder = ReminderService(db).create_reminder(user, payload)
    return _to_response(reminder)


@router.get("/", response_model=list[ReminderResponse])
def list_reminders(
    patient_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Active repeating reminders. Patients omit patient_id to see their own."""
    patient_id = patient_id or user.id
    _check_access(db, user, patient_id)
    return [_to_response(r) for r in ReminderService(db).list_reminders(patient_id)]


@router.post("/delete", response_model=dict)
def delete_reminder(
    payload: DeleteReminderRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service = ReminderService(db)
    reminder = service.get_reminder(payload.reminder_id)
    _check_access(db, user, reminder.patient_id)
    service.delete_reminder(reminder)
    return {"success": True}


@router.post("/{reminder_id}/status", response_model=ReminderResponse)
def update_reminder_status(
    reminder_id: int,
    payload: StatusUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Mark a reminder not started, in progress or completed."""
    reminder = ReminderService(db).get_reminder(reminder_id)
    _check_access(db, user, reminder.patient_id)
    reminder.status = payload.status.value
    db.commit()
    db.refresh(reminder)
    return _to_response(reminder)


@router.get("/schedule", response_model=list[ReminderOccurrenceResponse])
def get_schedule(
    patient_id: int | None = None,
    day: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """A day's reminders with their status. Patients omit patient_id to see their own."""
    patient_id = patient_id or user.id
    _check_access(db, user, patient_id)
    return ReminderService(db).day_schedule(patient_id, day)


@router.post("/{reminder_id}/respond", response_model=ReminderOccurrenceResponse)
def respond_to_reminder(
    reminder_id: int,
    payload: ReminderRespondRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """The patient taps "I've taken it" or "Remind me in 10 minutes"."""
    return ReminderService(db).respond(
        patient_id=user.id,
        reminder_id=reminder_id,
        scheduled_for=payload.scheduled_for,
        action=payload.action,
    )


@router.post("/{reminder_id}/voice", response_model=ReminderResponse)
def upload_reminder_voice(
    reminder_id: int,
    audio: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Caretaker's recorded message, played to the patient with the reminder."""
    service = ReminderService(db)
    reminder = service.get_reminder(reminder_id)
    _check_access(db, user, reminder.patient_id)
    return _to_response(service.attach_voice(reminder, audio))


@router.get("/{reminder_id}/voice")
def get_reminder_voice(
    reminder_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service = ReminderService(db)
    reminder = service.get_reminder(reminder_id)
    _check_access(db, user, reminder.patient_id)
    return FileResponse(service.get_voice_path(reminder), media_type="audio/wav")
