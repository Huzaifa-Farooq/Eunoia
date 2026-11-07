from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Enum
from datetime import datetime
import enum
from app.db.base_class import Base


class LinkCodePurpose(enum.Enum):
    LINK_CARETAKER = "link_caretaker"  # patient shares it so a caretaker can link
    JOIN_DEVICE = "join_device"        # caretaker shares it so the patient's phone can sign in


class LinkCode(Base):
    """Short-lived 6-digit code used for linking accounts or signing in a patient's device."""

    __tablename__ = "link_codes"

    id = Column(Integer, primary_key=True)
    code = Column(String(6), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    purpose = Column(Enum(LinkCodePurpose), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
