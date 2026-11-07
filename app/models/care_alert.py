from sqlalchemy import Column, Integer, Text, ForeignKey, DateTime, Enum
from datetime import datetime
import enum
from app.db.base_class import Base


class CareAlertType(enum.Enum):
    MISSED_REMINDER = "missed_reminder"
    HELP_REQUESTED = "help_requested"


class CareAlert(Base):
    """Something a patient's caretakers should know about."""

    __tablename__ = "care_alerts"

    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    alert_type = Column(Enum(CareAlertType), nullable=False)
    message = Column(Text, nullable=False)
    reminder_id = Column(Integer, ForeignKey("care_reminders.id", ondelete="SET NULL"), nullable=True)
    scheduled_for = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    handled_at = Column(DateTime, nullable=True)
    handled_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
