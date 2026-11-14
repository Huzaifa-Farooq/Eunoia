from sqlalchemy import Column, Integer, ForeignKey, DateTime, Enum, UniqueConstraint
from sqlalchemy.orm import relationship
import enum
from app.db.base_class import Base


class ReminderLogStatus(enum.Enum):
    TAKEN = "taken"
    SNOOZED = "snoozed"
    MISSED = "missed"


class ReminderLog(Base):
    """What happened to one occurrence of a reminder (e.g. Monday 7:00 PM)."""

    __tablename__ = "reminder_logs"
    __table_args__ = (UniqueConstraint("reminder_id", "scheduled_for", name="uq_reminder_log_occurrence"),)

    id = Column(Integer, primary_key=True)
    reminder_id = Column(Integer, ForeignKey("care_reminders.id", ondelete="CASCADE"), nullable=False, index=True)
    scheduled_for = Column(DateTime, nullable=False)
    status = Column(Enum(ReminderLogStatus), nullable=False)
    responded_at = Column(DateTime, nullable=True)
    snoozed_until = Column(DateTime, nullable=True)

    reminder = relationship("CareReminder", back_populates="logs")
