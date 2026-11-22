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
        created_by_name=reminder.created_by.name if reminder.created_by else None,
        title=reminder.title,
        details=reminder.details,
        time_of_day=reminder.time_of_day,
        repeat_days=reminder.repeat_day_list,
        scheduled_date=reminder.scheduled_date,
        requires_confirmation=reminder.requires_confirmation,
        alert_if_missed=reminder.alert_if_missed,
        alert_after_minutes=reminder.alert_after_minutes,
        has_voice=reminder.has_voice,
        is_active=reminder.is_active,
        created_at=reminder.created_at,
    )


def _check_access(db: Session, user: User, patient_id: int) -> None:
    if not CareService(db).can_manage_patient(user, patient_id):
        raise HTTPException(status_code=403, detail="You cannot manage reminders for this person")


def _visible_creator(user: User, patient_id: int) -> int | None:
    """People see every reminder set for them; a caretaker sees only the ones they created."""
    return None if user.id == patient_id else user.id


def _check_creator(user: User, reminder: CareReminder) -> None:
    """Only whoever created a reminder (for themselves or for a patient) can change or delete it."""
    if reminder.created_by_id != user.id:
        raise HTTPException(status_code=403, detail="Only the person who created this reminder can change it")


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
    """Active reminders (repeating and one-time). Omit patient_id to see your own (including the
    ones your caretakers set for you); a caretaker only sees the reminders they created."""
    patient_id = patient_id or user.id
    _check_access(db, user, patient_id)
    reminders = ReminderService(db).list_reminders(patient_id, _visible_creator(user, patient_id))
    return [_to_response(r) for r in reminders]


@router.post("/delete", response_model=dict)
def delete_reminder(
    payload: DeleteReminderRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service = ReminderService(db)
    reminder = service.get_reminder(payload.reminder_id)
    _check_creator(user, reminder)
    service.delete_reminder(reminder)
    return {"success": True}


@router.get("/schedule", response_model=list[ReminderOccurrenceResponse])
def get_schedule(
    patient_id: int | None = None,
    day: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """A day's reminders with their status. Omit patient_id to see your own; a caretaker only
    sees the reminders they created for the patient."""
    patient_id = patient_id or user.id
    _check_access(db, user, patient_id)
    return ReminderService(db).day_schedule(patient_id, day, _visible_creator(user, patient_id))


@router.post("/{reminder_id}/respond", response_model=ReminderOccurrenceResponse)
def respond_to_reminder(
    reminder_id: int,
    payload: ReminderRespondRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """The patient confirms one day's occurrence ("Mark as done") or snoozes it for 10 minutes.
    Only that occurrence changes; the same reminder on other days is not affected.
    A missed occurrence can still be marked done later."""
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
    _check_creator(user, reminder)
    return _to_response(service.attach_voice(reminder, audio))


@router.get("/{reminder_id}/voice")
def get_reminder_voice(
    reminder_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service = ReminderService(db)
    reminder = service.get_reminder(reminder_id)
    if user.id not in (reminder.patient_id, reminder.created_by_id):
        raise HTTPException(status_code=403, detail="You cannot open this reminder")
    return FileResponse(service.get_voice_path(reminder), media_type="audio/wav")
