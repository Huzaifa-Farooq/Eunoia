from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.rate_limit import client_key, code_attempt_limiter
from app.db.session import get_db
from app.api.deps import get_current_user, require_caretaker, verify_patient_access
from app.models.user import User
from app.models.care_link import CareLink
from app.models.message import Message
from app.services.care_service import CareService, to_link_response, to_code_response, to_alert_response
from app.services.alert_service import AlertService
from app.services.message_service import MessageService
import json

from app.core.security import hash_password
from app.models.email_code import EmailCodePurpose
from app.services.email_code_service import EmailCodeService, pending_response, verification_enabled
from app.schemas.care import (
    VerifyPatientRequest,
    AddPatientMemoryRequest,
    CareLinkResponse,
    CreatePatientRequest,
    CreatePatientResponse,
    HelpRequestResponse,
    LinkCodeResponse,
    LinkWithCodeRequest,
    PatientOverviewResponse,
    RemoveLinkRequest,
)
from app.schemas.timeline import TimelineMemoryResponse


router = APIRouter(prefix="/care", tags=["care"])


# ── Patient side ─────────────────────────────────────────────────────────────

@router.post("/link-code", response_model=LinkCodeResponse)
def create_link_code(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Shown on the patient's phone so a caretaker can type it in."""
    link_code = CareService(db).create_link_code(user)
    return to_code_response(link_code)


@router.get("/caretakers", response_model=list[CareLinkResponse])
def list_my_caretakers(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    links = CareService(db).list_caretakers(user.id)
    return [to_link_response(link, link.caretaker) for link in links]


@router.post("/help", response_model=HelpRequestResponse)
def request_help(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """"I need help" button: alerts every linked caretaker and returns who to call."""
    alert, caretakers = AlertService(db).request_help(user)
    return HelpRequestResponse(
        alert=to_alert_response(alert),
        caretakers=[to_link_response(link, link.caretaker) for link in caretakers],
    )


@router.post("/links/remove", response_model=dict)
def remove_link(
    payload: RemoveLinkRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Either side can end a link (a patient removing a caretaker, or the other way round)."""
    CareService(db).remove_link(payload.link_id, user)
    return {"success": True}


# ── Caretaker side ───────────────────────────────────────────────────────────

@router.post("/link", response_model=CareLinkResponse)
def link_with_code(
    payload: LinkWithCodeRequest,
    request: Request,
    db: Session = Depends(get_db),
    caretaker: User = Depends(require_caretaker),
):
    key = client_key(request)
    code_attempt_limiter.check(key)
    try:
        link = CareService(db).link_with_code(caretaker, payload.code, payload.relationship_type)
    except HTTPException as exc:
        if exc.status_code == 400:  # wrong or expired code
            code_attempt_limiter.record_failure(key)
        raise
    return to_link_response(link, link.patient)


@router.post("/patients/create", response_model=CreatePatientResponse)
def create_patient(
    payload: CreatePatientRequest,
    db: Session = Depends(get_db),
    caretaker: User = Depends(require_caretaker),
):
    """Creates the patient's account (email + password) and a one-time code to sign in their phone.
    With email codes on, a code goes to the patient's email first; the account is created at
    /care/patients/verify once that code is entered."""
    if verification_enabled():
        email = payload.email.strip().lower()
        if db.query(User).filter(User.email == email).first():
            raise HTTPException(status_code=409, detail="An account with this email already exists")
        details = json.dumps({
            "name": payload.name,
            "relationship_type": payload.relationship_type,
            "hashed_password": hash_password(payload.password),
        })
        row = EmailCodeService(db).start(EmailCodePurpose.PATIENT, email, caretaker.id, payload=details)
        return CreatePatientResponse(**pending_response(row))

    link, join_code = CareService(db).create_patient(
        caretaker, payload.name, payload.relationship_type, email=payload.email, password=payload.password
    )
    return CreatePatientResponse(
        patient=to_link_response(link, link.patient),
        join_code=to_code_response(join_code),
    )


@router.post("/patients/verify", response_model=CreatePatientResponse)
def verify_patient(
    payload: VerifyPatientRequest,
    request: Request,
    db: Session = Depends(get_db),
    caretaker: User = Depends(require_caretaker),
):
    """Creates the patient's account once the code sent to their email is entered."""
    key = client_key(request)
    code_attempt_limiter.check(key)
    try:
        row = EmailCodeService(db).verify(payload.verification_token, payload.code, (EmailCodePurpose.PATIENT,))
    except HTTPException as exc:
        if exc.status_code == 400:
            code_attempt_limiter.record_failure(key)
        raise
    if row.user_id != caretaker.id:
        raise HTTPException(status_code=403, detail="This code belongs to another caretaker")
    details = json.loads(row.payload or "{}")
    link, join_code = CareService(db).create_patient(
        caretaker,
        details.get("name") or "",
        details.get("relationship_type"),
        email=row.email,
        hashed_password=details.get("hashed_password"),
        email_verified=True,
    )
    return CreatePatientResponse(
        patient=to_link_response(link, link.patient),
        join_code=to_code_response(join_code),
    )


@router.get("/patients", response_model=list[CareLinkResponse])
def list_patients(
    db: Session = Depends(get_db),
    caretaker: User = Depends(require_caretaker),
):
    links = CareService(db).list_patients(caretaker.id)
    return [to_link_response(link, link.patient) for link in links]


@router.post("/patients/{patient_id}/join-code", response_model=LinkCodeResponse)
def create_join_code(
    patient_id: int,
    db: Session = Depends(get_db),
    caretaker: User = Depends(require_caretaker),
):
    """A new sign-in code for the patient's phone, e.g. when they get a new phone."""
    join_code = CareService(db).create_join_code(caretaker, patient_id)
    return to_code_response(join_code)


@router.get("/patients/{patient_id}/overview", response_model=PatientOverviewResponse)
def get_patient_overview(
    patient_id: int,
    db: Session = Depends(get_db),
    link: CareLink = Depends(verify_patient_access),
):
    return CareService(db).get_overview(link)


@router.get("/patients/{patient_id}/memories", response_model=list[TimelineMemoryResponse])
def list_patient_memories(
    patient_id: int,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
    link: CareLink = Depends(verify_patient_access),
):
    """Only the memories this caretaker added for the patient."""
    return CareService(db).list_patient_memories(patient_id, link.caretaker_id, limit=limit, offset=offset)


@router.post("/patients/{patient_id}/memories", response_model=TimelineMemoryResponse)
def add_patient_memory(
    patient_id: int,
    payload: AddPatientMemoryRequest,
    db: Session = Depends(get_db),
    caretaker: User = Depends(require_caretaker),
    _ = Depends(verify_patient_access),
):
    """e.g. "Your grandson Ali visits every Sunday" — saved into the patient's memories."""
    return CareService(db).add_memory_for_patient(caretaker, patient_id, payload.content)


@router.get("/patients/{patient_id}/memories/{message_id}/audio")
def get_patient_memory_audio(
    patient_id: int,
    message_id: int,
    db: Session = Depends(get_db),
    link: CareLink = Depends(verify_patient_access),
):
    message = db.get(Message, message_id)
    if message is None or message.added_by_user_id != link.caretaker_id:
        raise HTTPException(status_code=404, detail="Audio file not found")
    try:
        audio_path = MessageService(db).get_audio_path(message_id, patient_id)
    except HTTPException:
        raise HTTPException(status_code=404, detail="Audio file not found")
    return FileResponse(audio_path, media_type="audio/wav")
