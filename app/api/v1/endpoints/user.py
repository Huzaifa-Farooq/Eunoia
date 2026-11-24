from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.deps import get_current_user
from app.models.user import User
from app.services.auth_service import AuthService
from app.schemas.user import (
    ChangePasswordRequest,
    ReportEmailSettingsRequest,
    SendTestReportRequest,
    UpdateProfileRequest,
    UserResponse,
)
from app.services.email_report_service import EmailNotConfigured, EmailReportService, ReportKind


router = APIRouter(prefix="/users", tags=["users"])


def _to_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role.value,
        email_daily_report=bool(user.email_daily_report),
        email_weekly_report=bool(user.email_weekly_report),
    )


@router.get("/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user)):
    return _to_response(user)


@router.post("/me/update", response_model=UserResponse)
def update_me(
    payload: UpdateProfileRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _to_response(AuthService(db).update_profile(user, payload.name))


@router.post("/me/change-password", response_model=dict)
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    AuthService(db).change_password(user, payload.current_password, payload.new_password)
    return {"success": True}


@router.post("/me/report-emails", response_model=UserResponse)
def update_report_emails(
    payload: ReportEmailSettingsRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Caretakers: turn the daily (12:00 AM) and weekly (Monday 12:00 AM) Excel report emails on or off."""
    return _to_response(EmailReportService(db).update_settings(user, payload.daily, payload.weekly))


@router.post("/me/report-emails/send-test", response_model=dict)
def send_test_report(
    payload: SendTestReportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Sends the report to my email right now (works even if the setting is off)."""
    if payload.date and payload.date > datetime.now().date():
        raise HTTPException(status_code=400, detail="Pick today or an earlier date.")
    try:
        patients = EmailReportService(db).send_to_caretaker(user, ReportKind(payload.period), payload.date)
    except EmailNotConfigured as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception:
        raise HTTPException(status_code=502, detail="The email could not be sent. Check the server's SMTP settings.")
    if patients == 0:
        raise HTTPException(status_code=400, detail="You are not caring for anyone yet, so there is nothing to report.")
    return {"success": True, "patients": patients, "email": user.email}
