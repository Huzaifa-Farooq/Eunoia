"""
6-digit codes sent by email: on sign up, as the second step of login, when a caretaker
creates a patient account, and to reset a forgotten password. The client only gets an opaque `verification_token`; the code
itself is stored hashed and must be typed in from the email.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from email.message import EmailMessage

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.models.email_code import EmailCode, EmailCodePurpose
from app.services.email_sender import email_configured, send_email


logger = get_logger(__name__)

CODE_TTL = timedelta(minutes=10)
RESEND_AFTER = timedelta(seconds=30)
MAX_ATTEMPTS = 5

_SUBJECTS = {
    EmailCodePurpose.SIGNUP: "Confirm your email for Eunoia",
    EmailCodePurpose.LOGIN: "Your Eunoia sign-in code",
    EmailCodePurpose.PATIENT: "Confirm this email for a new Eunoia account",
    EmailCodePurpose.RESET: "Reset your Eunoia password",
}
_REASONS = {
    EmailCodePurpose.SIGNUP: "to finish creating your Eunoia account",
    EmailCodePurpose.LOGIN: "to sign in to Eunoia",
    EmailCodePurpose.PATIENT: "so your caretaker can finish setting up your Eunoia account",
    EmailCodePurpose.RESET: "to set a new Eunoia password",
}


def verification_enabled() -> bool:
    return settings.EMAIL_VERIFICATION_ENABLED


class EmailCodeService:
    def __init__(self, db: Session):
        self.db = db

    def _now(self) -> datetime:
        return datetime.utcnow()

    def _hash(self, token: str, code: str) -> str:
        return hmac.new(settings.SECRET_KEY.encode(), f"{token}:{code}".encode(), hashlib.sha256).hexdigest()

    @staticmethod
    def _new_code() -> str:
        return f"{secrets.randbelow(1_000_000):06d}"

    # ── Start / resend ─────────────────────────────────────────────────────

    def start(self, purpose: str, email: str, user_id: int, payload: str | None = None) -> EmailCode:
        now = self._now()
        # an older code for the same thing stops working once a new one is sent
        (
            self.db.query(EmailCode)
            .filter_by(user_id=user_id, purpose=purpose, email=email, used_at=None)
            .update({"used_at": now})
        )
        token = secrets.token_urlsafe(32)
        code = self._new_code()
        row = EmailCode(
            token=token,
            purpose=purpose,
            email=email,
            user_id=user_id,
            payload=payload,
            code_hash=self._hash(token, code),
            attempts=0,
            expires_at=now + CODE_TTL,
            sent_at=now,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        self._deliver(row, code)
        return row

    def seconds_until_next(self, purpose: str, user_id: int) -> int:
        """How long this account must wait before another code of this kind is sent (0 = now)."""
        last = (
            self.db.query(EmailCode)
            .filter_by(user_id=user_id, purpose=purpose)
            .order_by(EmailCode.sent_at.desc())
            .first()
        )
        if not last:
            return 0
        wait = (last.sent_at + RESEND_AFTER - self._now()).total_seconds()
        return int(wait) + 1 if wait > 0 else 0

    def resend(self, token: str) -> EmailCode:
        row = self._get_open(token)
        now = self._now()
        wait = (row.sent_at + RESEND_AFTER - now).total_seconds()
        if wait > 0:
            raise HTTPException(status_code=429, detail=f"Please wait {int(wait) + 1} seconds before asking for a new code.")
        code = self._new_code()
        row.code_hash = self._hash(row.token, code)
        row.attempts = 0
        row.sent_at = now
        row.expires_at = now + CODE_TTL
        self.db.commit()
        self._deliver(row, code)
        return row

    # ── Verify ─────────────────────────────────────────────────────────────

    def verify(self, token: str, code: str, purposes: tuple[str, ...]) -> EmailCode:
        row = self._get_open(token)
        if row.purpose not in purposes:
            raise HTTPException(status_code=400, detail="This code is for something else.")
        if self._now() > row.expires_at:
            raise HTTPException(status_code=400, detail="This code has expired. Send a new one.")
        if row.attempts >= MAX_ATTEMPTS:
            raise HTTPException(status_code=400, detail="Too many wrong tries. Send a new code.")
        if not hmac.compare_digest(row.code_hash, self._hash(row.token, code.strip())):
            row.attempts += 1
            self.db.commit()
            left = MAX_ATTEMPTS - row.attempts
            raise HTTPException(
                status_code=400,
                detail=f"Wrong code. {left} {'try' if left == 1 else 'tries'} left." if left else "Too many wrong tries. Send a new code.",
            )
        row.used_at = self._now()
        self.db.commit()
        return row

    def _get_open(self, token: str) -> EmailCode:
        row = self.db.query(EmailCode).filter_by(token=token).first()
        if not row or row.used_at is not None:
            raise HTTPException(status_code=400, detail="This code is no longer valid. Please start again.")
        return row

    # ── Email ──────────────────────────────────────────────────────────────

    def _deliver(self, row: EmailCode, code: str) -> None:
        if not email_configured():
            # Local testing without SMTP: read the code from the server log.
            logger.warning("[email not configured] {} code for {}: {}", row.purpose, row.email, code)
            return
        msg = EmailMessage()
        msg["Subject"] = f"{code} is your Eunoia code"
        msg["To"] = row.email
        msg.set_content(
            f"{_SUBJECTS[row.purpose]}\n\n"
            f"Your code is: {code}\n\n"
            f"Enter it in the app {_REASONS[row.purpose]}. It expires in {int(CODE_TTL.total_seconds() // 60)} minutes.\n\n"
            "If you didn't ask for this, you can ignore this email.\n\n— Eunoia"
        )
        try:
            send_email(msg)
        except Exception as e:  # noqa: BLE001
            logger.exception("Could not send {} code to {}: {}", row.purpose, row.email, e)
            raise HTTPException(status_code=502, detail="We couldn't send the code email. Please try again in a moment.")


def pending_response(row: EmailCode) -> dict:
    """What the API returns instead of tokens / the new account until the code is entered."""
    return {
        "verification_required": True,
        "verification_token": row.token,
        "purpose": row.purpose,
        "email": row.email,
        "expires_in_seconds": int(CODE_TTL.total_seconds()),
        "resend_after_seconds": int(RESEND_AFTER.total_seconds()),
    }
