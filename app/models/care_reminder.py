from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, Time, Boolean
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.base_class import Base


ALL_DAYS = "0,1,2,3,4,5,6"  # Monday = 0 ... Sunday = 6 (same as datetime.weekday())


class CareReminder(Base):
    """A repeating reminder for a patient, usually set by a caretaker (e.g. medicine)."""

    __tablename__ = "care_reminders"

    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    title = Column(String, nullable=False)
    details = Column(Text, nullable=True)
    time_of_day = Column(Time, nullable=False)
    repeat_days = Column(String, nullable=False, default=ALL_DAYS)
    requires_confirmation = Column(Boolean, nullable=False, default=True)
    alert_if_missed = Column(Boolean, nullable=False, default=True)
    alert_after_minutes = Column(Integer, nullable=False, default=30)
    audio_file_id = Column(Integer, ForeignKey("audio_files.id", ondelete="SET NULL"), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    # No status column on purpose: "done" belongs to one day's occurrence (see ReminderLog),
    # so a daily reminder starts fresh every day.
    created_at = Column(DateTime, default=datetime.utcnow)

    audio_file = relationship("AudioFile")
    created_by = relationship("User", foreign_keys=[created_by_id])
    logs = relationship(
        "ReminderLog",
        back_populates="reminder",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def repeat_day_list(self) -> list[int]:
        return [int(d) for d in (self.repeat_days or "").split(",") if d.strip().isdigit()]

    @property
    def has_voice(self) -> bool:
        return self.audio_file_id is not None
