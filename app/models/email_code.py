from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text

from app.db.base_class import Base


class EmailCodePurpose:
    SIGNUP = "signup"    # prove the email of a new account
    LOGIN = "login"      # second step after the password
    PATIENT = "patient"  # caretaker creating a patient account; created only once verified
    RESET = "reset"      # forgot password: the code allows setting a new one


class EmailCode(Base):
    """A 6-digit code emailed to someone. The client only holds `token`; the code itself is hashed."""

    __tablename__ = "email_codes"

    id = Column(Integer, primary_key=True)
    token = Column(String(64), unique=True, nullable=False, index=True)
    purpose = Column(String(20), nullable=False)
    email = Column(String, nullable=False)
    # signup/login: the account signing in. patient: the caretaker creating the account.
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    payload = Column(Text, nullable=True)  # patient: JSON with name, relationship, hashed password
    code_hash = Column(String(64), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    expires_at = Column(DateTime, nullable=False)
    sent_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
