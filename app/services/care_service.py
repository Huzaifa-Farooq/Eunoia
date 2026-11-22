import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.core.logging import get_logger

from app.repositories.user_repository import UserRepository
from app.repositories.care_link_repository import CareLinkRepository
from app.repositories.link_code_repository import LinkCodeRepository
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository

from app.services.reminder_service import ReminderService
from app.services.alert_service import AlertService
from app.services.timeline_service import TimelineService

from app.models.user import User, UserRole
from app.core.security import hash_password
from app.models.care_link import CareLink
from app.models.link_code import LinkCode, LinkCodePurpose

from app.schemas.care import CareLinkResponse, LinkCodeResponse, PatientOverviewResponse
from app.schemas.alert import AlertResponse
from app.schemas.timeline import TimelineMemoryResponse


logger = get_logger(__name__)


LINK_CODE_TTL = timedelta(minutes=10)  # patient → caretaker linking
JOIN_CODE_TTL = timedelta(hours=24)    # signing in the patient's phone
PATIENT_EMAIL_DOMAIN = "patients.eunoia.local"


class CareService:
    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)
        self.link_repo = CareLinkRepository(db)
        self.code_repo = LinkCodeRepository(db)
        self.convo_repo = ConversationRepository(db)
        self.msg_repo = MessageRepository(db)

    def _now(self) -> datetime:
        return datetime.utcnow()

    def _generate_code(self) -> str:
        now = self._now()
        for _ in range(20):
            code = f"{secrets.randbelow(1_000_000):06d}"
            if not self.code_repo.is_code_in_use(code, now):
                return code
        raise HTTPException(status_code=503, detail="Could not create a code, please try again")

    # ── Linking ─────────────────────────────────────────────────────────────

    def create_link_code(self, patient: User) -> LinkCode:
        """Anyone can create a code so someone else can look after them."""
        return self.code_repo.create(
            code=self._generate_code(),
            patient_id=patient.id,
            purpose=LinkCodePurpose.LINK_CARETAKER,
            expires_at=self._now() + LINK_CODE_TTL,
            created_by_id=patient.id,
        )

    def link_with_code(self, caretaker: User, code: str, relationship_type: str | None) -> CareLink:
        now = self._now()
        link_code = self.code_repo.get_valid(code.strip(), LinkCodePurpose.LINK_CARETAKER, now)
        if not link_code:
            raise HTTPException(status_code=400, detail="This code is wrong or has expired")
        if link_code.patient_id == caretaker.id:
            raise HTTPException(status_code=400, detail="You cannot link to yourself")

        self.code_repo.mark_used(link_code, now)
        existing = self.link_repo.get_active(caretaker.id, link_code.patient_id)
        if existing:
            return existing

        link = self.link_repo.create(caretaker.id, link_code.patient_id, relationship_type)
        logger.info("Care link created caretaker_id={} patient_id={}", caretaker.id, link_code.patient_id)
        return link

    def create_patient(
            self,
            caretaker: User,
            name: str,
            relationship_type: str | None,
            email: str | None = None,
            password: str | None = None,
            hashed_password: str | None = None,
            email_verified: bool = False,
        ) -> tuple[CareLink, LinkCode]:
        """Caretaker sets up the patient's account. They can sign in with the email and
        password, or on their phone with the one-time join code."""
        if email:
            email = email.strip().lower()
            if self.user_repo.get_user_by_email(email):
                raise HTTPException(status_code=409, detail="An account with this email already exists")
        patient = self.user_repo.create_user(
            name=name.strip(),
            email=email or f"patient-{uuid.uuid4().hex[:12]}@{PATIENT_EMAIL_DOMAIN}",
            hashed_password=hashed_password or (hash_password(password) if password else None),
            role=UserRole.PATIENT,
        )
        if email_verified:
            patient.email_verified = True
            self.db.commit()
        self.convo_repo.get_or_create_by_user_id(patient.id)
        link = self.link_repo.create(caretaker.id, patient.id, relationship_type)
        join_code = self._create_join_code(caretaker, patient)
        logger.info("Patient account created caretaker_id={} patient_id={}", caretaker.id, patient.id)
        return link, join_code

    def create_join_code(self, caretaker: User, patient_id: int) -> LinkCode:
        link = self.get_active_link(caretaker.id, patient_id)
        if not link:
            raise HTTPException(status_code=403, detail="You do not care for this person")
        patient = self.user_repo.get_user_by_id(patient_id)
        if not patient or patient.role != UserRole.PATIENT:
            # people who manage their own account sign in with their own password
            raise HTTPException(status_code=400, detail="This person signs in with their own account")
        return self._create_join_code(caretaker, patient)

    def _create_join_code(self, caretaker: User, patient: User) -> LinkCode:
        return self.code_repo.create(
            code=self._generate_code(),
            patient_id=patient.id,
            purpose=LinkCodePurpose.JOIN_DEVICE,
            expires_at=self._now() + JOIN_CODE_TTL,
            created_by_id=caretaker.id,
        )

    def join_with_code(self, code: str) -> User:
        """Signs in the patient's phone with a code instead of a password."""
        now = self._now()
        link_code = self.code_repo.get_valid(code.strip(), LinkCodePurpose.JOIN_DEVICE, now)
        if not link_code:
            raise HTTPException(status_code=400, detail="This code is wrong or has expired")
        patient = self.user_repo.get_user_by_id(link_code.patient_id)
        if not patient:
            raise HTTPException(status_code=404, detail="Account not found")
        self.code_repo.mark_used(link_code, now)
        return patient

    def list_patients(self, caretaker_id: int) -> list[CareLink]:
        return self.link_repo.list_active_by_caretaker(caretaker_id)

    def list_caretakers(self, patient_id: int) -> list[CareLink]:
        return self.link_repo.list_active_by_patient(patient_id)

    def remove_link(self, link_id: int, user: User) -> CareLink:
        link = self.link_repo.get(link_id)
        if not link or user.id not in (link.caretaker_id, link.patient_id):
            raise HTTPException(status_code=404, detail="Link not found")
        return self.link_repo.remove(link)

    def get_active_link(self, caretaker_id: int, patient_id: int) -> CareLink | None:
        return self.link_repo.get_active(caretaker_id, patient_id)

    def can_manage_patient(self, user: User, patient_id: int) -> bool:
        """People can always manage their own reminders; caretakers need an active link."""
        return user.id == patient_id or self.get_active_link(user.id, patient_id) is not None

    # ── Patient data for caretakers ─────────────────────────────────────────

    def get_patient_conversation_id(self, patient_id: int) -> int:
        return self.convo_repo.get_or_create_by_user_id(patient_id).id

    def last_active_at(self, patient_id: int) -> datetime | None:
        conversation = self.convo_repo.get_by_user_id(patient_id)
        if not conversation:
            return None
        latest = self.msg_repo.get_latest_user_message(conversation.id)
        return latest.created_at if latest else None

    def list_patient_memories(
            self,
            patient_id: int,
            caretaker_id: int,
            limit: int = 20,
            offset: int = 0,
        ) -> list[TimelineMemoryResponse]:
        """Only the memories this caretaker added for the patient, never the patient's own."""
        return TimelineService(self.db).list_memories(
            user_id=patient_id,
            conversation_id=self.get_patient_conversation_id(patient_id),
            limit=limit,
            offset=offset,
            added_by_user_id=caretaker_id,
        )

    def add_memory_for_patient(self, caretaker: User, patient_id: int, content: str) -> TimelineMemoryResponse:
        # imported here so creating a CareService does not load the AI models
        from app.services.message_service import MessageService

        conversation_id = self.get_patient_conversation_id(patient_id)
        reply = MessageService(self.db).send_message(
            conversation_id=conversation_id,
            user_id=patient_id,
            operation="memorize",
            user_text=content,
            added_by_user_id=caretaker.id,
        )
        memory = TimelineService(self.db).get_memory_detail(
            user_id=patient_id,
            conversation_id=conversation_id,
            message_id=reply.in_reply_to_message_id,
        )
        if not memory:
            raise HTTPException(status_code=500, detail="Memory was not saved")
        return memory

    def get_overview(self, link: CareLink) -> PatientOverviewResponse:
        patient = link.patient
        alert_service = AlertService(self.db)
        caretaker_id = link.caretaker_id
        # only this caretaker's reminders; also raises missed-reminder alerts
        today = ReminderService(self.db).day_schedule(patient.id, created_by_id=caretaker_id)

        return PatientOverviewResponse(
            patient_id=patient.id,
            name=patient.name,
            relationship_type=link.relationship_type,
            last_active_at=self.last_active_at(patient.id),
            reminders_total=len(today),
            reminders_done=sum(1 for o in today if o.status.value == "done"),
            today_reminders=today,
            open_alerts=alert_service.count_open(patient.id, caretaker_id),
            latest_alerts=[
                to_alert_response(a)
                for a in alert_service.alert_repo.list_by_patient(
                    patient.id, only_open=True, limit=3, caretaker_id=caretaker_id
                )
            ],
            recent_memories=self.list_patient_memories(patient.id, caretaker_id, limit=3),
        )


# ── Response helpers ─────────────────────────────────────────────────────────

def to_link_response(link: CareLink, other: User) -> CareLinkResponse:
    return CareLinkResponse(
        link_id=link.id,
        user_id=other.id,
        name=other.name,
        role=other.role.value,
        relationship_type=link.relationship_type,
        linked_at=link.created_at,
    )


def to_code_response(link_code: LinkCode) -> LinkCodeResponse:
    return LinkCodeResponse(code=link_code.code, expires_at=link_code.expires_at)


def to_alert_response(alert) -> AlertResponse:
    return AlertResponse(
        id=alert.id,
        patient_id=alert.patient_id,
        alert_type=alert.alert_type.value,
        message=alert.message,
        reminder_id=alert.reminder_id,
        scheduled_for=alert.scheduled_for,
        created_at=alert.created_at,
        handled_at=alert.handled_at,
    )
