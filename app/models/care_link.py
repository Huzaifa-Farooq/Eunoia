from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Enum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from app.db.base_class import Base


class CareLinkStatus(enum.Enum):
    ACTIVE = "active"
    REMOVED = "removed"


class CareLink(Base):
    """Connects a caretaker account to a patient account."""

    __tablename__ = "care_links"

    id = Column(Integer, primary_key=True)
    caretaker_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    relationship_type = Column(String, nullable=True)  # e.g. "Son / Daughter", "Nurse"
    status = Column(Enum(CareLinkStatus), nullable=False, default=CareLinkStatus.ACTIVE)
    created_at = Column(DateTime, default=datetime.utcnow)
    removed_at = Column(DateTime, nullable=True)

    caretaker = relationship("User", foreign_keys=[caretaker_id])
    patient = relationship("User", foreign_keys=[patient_id])
