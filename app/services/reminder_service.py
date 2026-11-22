from sqlalchemy.orm import Session
from fastapi import HTTPException, UploadFile
from datetime import date, datetime, time, timedelta

from app.core.logging import get_logger

from app.repositories.care_reminder_repository import CareReminderRepository
from app.repositories.reminder_log_repository import ReminderLogRepository
from app.repositories.care_alert_repository import CareAlertRepository

from app.models.care_reminder import CareReminder
from app.models.reminder_log import ReminderLog, ReminderLogStatus
from app.models.care_alert import CareAlert, CareAlertType
from app.models.user import User

from app.schemas.reminder import (
    ReminderCreateRequest,
    ReminderAction,
    ReminderOccurrenceResponse,
    OccurrenceStatus,
)


logger = get_logger(__name__)


SNOOZE_MINUTES = 10


class ReminderService:
    """
    Reminder times are wall-clock times (e.g. 7:00 PM), compared with the server's local time.
    The patient's phone and the server are expected to be in the same time zone.
    """

    def __init__(self, db: Session):
        self.db = db
        self.reminder_repo = CareReminderRepository(db)
        self.log_repo = ReminderLogRepository(db)
        self.alert_repo = CareAlertRepository(db)

    def _now(self) -> datetime:
        return datetime.now()

    def _utc_offset(self) -> timedelta:
        return datetime.now() - datetime.utcnow()

    # ── CRUD ────────────────────────────────────────────────────────────────

    def create_reminder(self, created_by: User, data: ReminderCreateRequest) -> CareReminder:
        time_of_day = data.time_of_day.replace(second=0, microsecond=0, tzinfo=None)
        if data.scheduled_date is not None:
            if datetime.combine(data.scheduled_date, time_of_day) <= self._now():
                raise HTTPException(status_code=400, detail="Choose a date and time in the future")
        return self.reminder_repo.create(
            patient_id=data.patient_id,
            created_by_id=created_by.id,
            title=data.title.strip(),
            details=(data.details or "").strip() or None,
            time_of_day=time_of_day,
            repeat_days=data.repeat_days,
            scheduled_date=data.scheduled_date,
            requires_confirmation=data.requires_confirmation,
            alert_if_missed=data.alert_if_missed,
            alert_after_minutes=data.alert_after_minutes,
        )

    def list_reminders(self, patient_id: int, created_by_id: int | None = None) -> list[CareReminder]:
        return self.reminder_repo.list_active_by_patient(patient_id, created_by_id)

    def get_reminder(self, reminder_id: int) -> CareReminder:
        reminder = self.reminder_repo.get(reminder_id)
        if not reminder or not reminder.is_active:
            raise HTTPException(status_code=404, detail="Reminder not found")
        return reminder

    def delete_reminder(self, reminder: CareReminder) -> CareReminder:
        return self.reminder_repo.deactivate(reminder)

    def attach_voice(self, reminder: CareReminder, audio_file: UploadFile) -> CareReminder:
        # imported here so creating a ReminderService does not load the speech model
        from app.services.audio_file_service import AudioFileService

        audio_service = AudioFileService(self.db)
        previous = reminder.audio_file
        saved = audio_service.save_audio_file(audio_file)
        reminder = self.reminder_repo.set_audio_file(reminder, saved.id)
        if previous:
            audio_service.delete_audio_file_with_storage(previous)
        return reminder

    def get_voice_path(self, reminder: CareReminder) -> str:
        if not reminder.audio_file or not reminder.audio_file.public_url:
            raise HTTPException(status_code=404, detail="This reminder has no voice message")
        return reminder.audio_file.public_url

    # ── Schedule ────────────────────────────────────────────────────────────

    def occurrence_on(self, reminder: CareReminder, day: date) -> datetime | None:
        """When this reminder happens on `day`, or None if it does not happen that day
        (not a repeat day, not the one-time date) or the reminder did not exist yet."""
        if reminder.is_one_time:
            if day != reminder.scheduled_date:
                return None
        elif day.weekday() not in reminder.repeat_day_list:
            return None
        scheduled_for = datetime.combine(day, reminder.time_of_day.replace(tzinfo=None))
        if reminder.created_at:
            created_local = reminder.created_at + self._utc_offset()
            if scheduled_for < created_local.replace(second=0, microsecond=0):
                return None
        return scheduled_for

    def _status(
            self,
            reminder: CareReminder,
            scheduled_for: datetime,
            log: ReminderLog | None,
            now: datetime,
        ) -> OccurrenceStatus:
        if log and log.status == ReminderLogStatus.TAKEN:
            return OccurrenceStatus.DONE
        if log and log.status == ReminderLogStatus.MISSED:
            return OccurrenceStatus.MISSED

        due_at = scheduled_for
        if log and log.status == ReminderLogStatus.SNOOZED and log.snoozed_until:
            due_at = log.snoozed_until
            if now < due_at:
                return OccurrenceStatus.SNOOZED

        if now < scheduled_for:
            return OccurrenceStatus.UPCOMING
        if not reminder.requires_confirmation:
            return OccurrenceStatus.DONE
        if reminder.alert_if_missed and now >= due_at + timedelta(minutes=reminder.alert_after_minutes):
            return OccurrenceStatus.MISSED
        return OccurrenceStatus.DUE

    def _to_occurrence(
            self,
            reminder: CareReminder,
            scheduled_for: datetime,
            log: ReminderLog | None,
            now: datetime,
        ) -> ReminderOccurrenceResponse:
        status = self._status(reminder, scheduled_for, log, now)
        return ReminderOccurrenceResponse(
            reminder_id=reminder.id,
            title=reminder.title,
            details=reminder.details,
            scheduled_for=scheduled_for,
            status=status,
            requires_confirmation=reminder.requires_confirmation,
            has_voice=reminder.has_voice,
            created_by_name=reminder.created_by.name if reminder.created_by else None,
            responded_at=log.responded_at if log else None,
            snoozed_until=log.snoozed_until if log and status == OccurrenceStatus.SNOOZED else None,
        )

    def day_schedule(
            self,
            patient_id: int,
            day: date | None = None,
            created_by_id: int | None = None,
        ) -> list[ReminderOccurrenceResponse]:
        """A day's reminders; with `created_by_id`, only the ones that person created."""
        now = self._now()
        day = day or now.date()
        self.check_missed(patient_id)

        reminders = self.reminder_repo.list_active_by_patient(patient_id, created_by_id)
        occurrences = [(r, self.occurrence_on(r, day)) for r in reminders]
        occurrences = [(r, at) for r, at in occurrences if at is not None]

        logs = self.log_repo.list_for_reminders(
            [r.id for r, _ in occurrences],
            datetime.combine(day, time.min),
            datetime.combine(day, time.max),
        )
        logs_by_key = {(log.reminder_id, log.scheduled_for): log for log in logs}

        result = [
            self._to_occurrence(r, at, logs_by_key.get((r.id, at)), now)
            for r, at in occurrences
        ]
        return sorted(result, key=lambda o: o.scheduled_for)

    def occurrences_between(
            self,
            patient_id: int,
            start: date,
            end: date,
            max_days: int = 400,
        ) -> list[tuple[CareReminder, list[ReminderOccurrenceResponse]]]:
        """Every active reminder that happens between `start` and `end` (inclusive), with its
        occurrences and their status. Used by recall/summarize for date-range questions."""
        if end < start:
            start, end = end, start
        end = min(end, start + timedelta(days=max_days))
        now = self._now()

        reminders = self.reminder_repo.list_active_by_patient(patient_id)
        logs = self.log_repo.list_for_reminders(
            [r.id for r in reminders],
            datetime.combine(start, time.min),
            datetime.combine(end, time.max),
        )
        logs_by_key = {(log.reminder_id, log.scheduled_for): log for log in logs}

        result = []
        for reminder in reminders:
            if reminder.is_one_time and not (start <= reminder.scheduled_date <= end):
                continue
            days = [reminder.scheduled_date] if reminder.is_one_time else [
                start + timedelta(days=i) for i in range((end - start).days + 1)
            ]
            occurrences = []
            for day in days:
                at = self.occurrence_on(reminder, day)
                if at is not None:
                    occurrences.append(self._to_occurrence(reminder, at, logs_by_key.get((reminder.id, at)), now))
            if occurrences:
                result.append((reminder, occurrences))
        return result

    def respond(
            self,
            patient_id: int,
            reminder_id: int,
            scheduled_for: datetime,
            action: ReminderAction,
        ) -> ReminderOccurrenceResponse:
        reminder = self.get_reminder(reminder_id)
        if reminder.patient_id != patient_id:
            raise HTTPException(status_code=403, detail="This reminder belongs to someone else")

        scheduled_for = scheduled_for.replace(tzinfo=None, second=0, microsecond=0)
        if self.occurrence_on(reminder, scheduled_for.date()) != scheduled_for:
            raise HTTPException(status_code=400, detail="This reminder is not scheduled at that time")

        now = self._now()
        if action == ReminderAction.TAKEN:
            log = self.log_repo.save(reminder.id, scheduled_for, ReminderLogStatus.TAKEN, responded_at=now)
        else:
            log = self.log_repo.save(
                reminder.id,
                scheduled_for,
                ReminderLogStatus.SNOOZED,
                responded_at=now,
                snoozed_until=now + timedelta(minutes=SNOOZE_MINUTES),
            )
        return self._to_occurrence(reminder, scheduled_for, log, now)

    # ── Missed reminders ────────────────────────────────────────────────────

    def check_missed(self, patient_id: int) -> list[CareAlert]:
        """
        Marks yesterday's and today's unconfirmed reminders as missed and raises one alert per
        missed occurrence. There is no background job yet, so this runs whenever schedules or
        alerts are read. Reminders people set for themselves never raise caretaker alerts.
        """
        now = self._now()
        created: list[CareAlert] = []

        for reminder in self.reminder_repo.list_active_by_patient(patient_id):
            if not (reminder.requires_confirmation and reminder.alert_if_missed):
                continue
            if reminder.created_by_id == reminder.patient_id:
                continue  # self-reminder: nobody else to alert

            for day in (now.date() - timedelta(days=1), now.date()):
                scheduled_for = self.occurrence_on(reminder, day)
                if scheduled_for is None:
                    continue

                log = self.log_repo.get(reminder.id, scheduled_for)
                if self._status(reminder, scheduled_for, log, now) != OccurrenceStatus.MISSED:
                    continue

                if not log or log.status != ReminderLogStatus.MISSED:
                    self.log_repo.save(reminder.id, scheduled_for, ReminderLogStatus.MISSED)

                if not self.alert_repo.exists_for_occurrence(reminder.id, scheduled_for):
                    alert = self.alert_repo.create(
                        patient_id=patient_id,
                        alert_type=CareAlertType.MISSED_REMINDER,
                        message=f"{reminder.title} was not confirmed (due {_format_time(scheduled_for)})",
                        reminder_id=reminder.id,
                        scheduled_for=scheduled_for,
                    )
                    logger.info("Missed reminder alert created patient_id={} reminder_id={}", patient_id, reminder.id)
                    created.append(alert)

        return created


def _format_time(value: datetime) -> str:
    hour = value.hour % 12 or 12
    return f"{hour}:{value.minute:02d} {'PM' if value.hour >= 12 else 'AM'}"
