"""
Caretaker email reports: one Excel file per patient with their reminders and how each one went,
emailed to caretakers who switched the report on in Settings.

Sent by the scheduler process (app/scheduler.py): daily at 12:00 AM for the day that just ended,
weekly on Monday 12:00 AM for the week that just ended (Monday to Sunday).
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from enum import Enum
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from app.services.email_sender import EmailNotConfigured, send_email, sender_address  # noqa: F401 (re-exported)
from app.core.logging import get_logger
from app.models.care_link import CareLink, CareLinkStatus
from app.models.care_reminder import CareReminder
from app.models.user import User, UserRole
from app.schemas.reminder import OccurrenceStatus
from app.services.reminder_service import ReminderService


logger = get_logger(__name__)

XLSX_TYPE = ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet")
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Excel cell colours (the workbook's own palette, kept in one place)
HEADER_FILL = "1B6EC2"
HEADER_TEXT = "FFFFFF"
STATUS_FILLS = {
    "Done": "E5F6EE",
    "Missed": "FDECEE",
    "Not confirmed yet": "FEF3E0",
    "Snoozed": "EFE8FC",
    "Later today": "E3EEFA",
}


class ReportKind(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"


@dataclass
class PatientReport:
    patient: User
    start: date
    end: date
    filename: str
    content: bytes
    total: int
    done: int
    missed: int


def report_range(kind: ReportKind, now: datetime) -> tuple[date, date]:
    """The finished period a report covers: yesterday, or last Monday-Sunday."""
    today = now.date()
    if kind == ReportKind.DAILY:
        day = today - timedelta(days=1)
        return day, day
    this_monday = today - timedelta(days=today.weekday())
    return this_monday - timedelta(days=7), this_monday - timedelta(days=1)


def _status_label(status: OccurrenceStatus, day: date, today: date) -> str:
    if status == OccurrenceStatus.DONE:
        return "Done"
    if status == OccurrenceStatus.MISSED or day < today:
        return "Missed"  # a past day that was never confirmed
    return {
        OccurrenceStatus.DUE: "Not confirmed yet",
        OccurrenceStatus.SNOOZED: "Snoozed",
        OccurrenceStatus.UPCOMING: "Later today",
    }[status]


def _fmt_time(value: datetime | None) -> str:
    if value is None:
        return ""
    hour = value.hour % 12 or 12
    return f"{hour}:{value.minute:02d} {'PM' if value.hour >= 12 else 'AM'}"


def _repeat_label(days: list[int]) -> str:
    if len(days) == 7:
        return "Every day"
    if days == [0, 1, 2, 3, 4]:
        return "Weekdays"
    return ", ".join(DAY_NAMES[d] for d in days)


class EmailReportService:
    def __init__(self, db: Session):
        self.db = db
        self.reminders = ReminderService(db)

    def _now(self) -> datetime:
        return datetime.now()

    # ── Settings ───────────────────────────────────────────────────────────

    def update_settings(self, user: User, daily: bool | None, weekly: bool | None) -> User:
        if daily is not None:
            user.email_daily_report = daily
        if weekly is not None:
            user.email_weekly_report = weekly
        self.db.commit()
        self.db.refresh(user)
        return user

    # ── Excel ──────────────────────────────────────────────────────────────

    def build_patient_report(self, patient: User, start: date, end: date, caretaker: User) -> PatientReport:
        """Only reminders `caretaker` created for the patient; the patient's own reminders are left out."""
        today = self._now().date()
        rows = []
        for i in range((end - start).days + 1):
            day = start + timedelta(days=i)
            if day > today:
                break
            for occ in self.reminders.day_schedule(patient.id, day, created_by_id=caretaker.id):
                rows.append((day, occ, _status_label(occ.status, day, today)))

        total = len(rows)
        done = sum(1 for *_, label in rows if label == "Done")
        missed = sum(1 for *_, label in rows if label == "Missed")
        name = patient.name or patient.email
        period = start.strftime("%d %b %Y") if start == end else f"{start:%d %b} – {end:%d %b %Y}"

        wb = Workbook()

        # Summary
        ws = wb.active
        ws.title = "Summary"
        ws.append(["Eunoia care report"])
        ws["A1"].font = Font(bold=True, size=14)
        ws.append([])
        for label, value in [
            ("Patient", name),
            ("Period", period),
            ("Reminders scheduled", total),
            ("Done", done),
            ("Missed", missed),
            ("Other (still open)", total - done - missed),
            ("Completion rate", f"{round(done * 100 / total)}%" if total else "–"),
            ("Generated", self._now().strftime("%d %b %Y, %I:%M %p")),
        ]:
            ws.append([label, value])
            ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
        ws.column_dimensions["A"].width = 24
        ws.column_dimensions["B"].width = 34

        # Every occurrence and how it went
        ws = wb.create_sheet("Reminders")
        self._header(ws, ["Date", "Day", "Time", "Reminder", "Details", "Status", "Confirmed at", "Set by"])
        for day, occ, label in rows:
            ws.append([
                day.strftime("%d %b %Y"),
                DAY_NAMES[day.weekday()],
                _fmt_time(occ.scheduled_for),
                occ.title,
                occ.details or "",
                label,
                _fmt_time(occ.responded_at) if label == "Done" else "",
                occ.created_by_name or "",
            ])
            fill = STATUS_FILLS.get(label)
            if fill:
                ws.cell(row=ws.max_row, column=6).fill = PatternFill("solid", fgColor=fill)
        if not rows:
            ws.append(["No reminders were scheduled in this period."])
        self._widths(ws, [14, 7, 10, 30, 30, 18, 14, 18])

        # The reminders as they are set up now
        ws = wb.create_sheet("Reminder setup")
        self._header(ws, ["Reminder", "Details", "Time", "Repeats", "Asks to confirm", "Alert if missed after"])
        active = (
            self.db.query(CareReminder)
            .filter_by(patient_id=patient.id, created_by_id=caretaker.id, is_active=True)
            .order_by(CareReminder.time_of_day.asc())
            .all()
        )
        for r in active:
            ws.append([
                r.title,
                r.details or "",
                _fmt_time(datetime.combine(start, r.time_of_day)),
                f"Once on {r.scheduled_date:%d %b %Y}" if r.is_one_time else _repeat_label(r.repeat_day_list),
                "Yes" if r.requires_confirmation else "No",
                f"{r.alert_after_minutes} min" if r.alert_if_missed else "Off",
            ])
        if not active:
            ws.append(["No active reminders."])
        self._widths(ws, [30, 30, 10, 26, 16, 20])

        buffer = BytesIO()
        wb.save(buffer)
        slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-") or f"patient-{patient.id}"
        filename = f"{slug}_{start:%Y-%m-%d}.xlsx" if start == end else f"{slug}_{start:%Y-%m-%d}_to_{end:%Y-%m-%d}.xlsx"
        return PatientReport(patient, start, end, filename, buffer.getvalue(), total, done, missed)

    def _header(self, ws, titles: list[str]) -> None:
        ws.append(titles)
        for cell in ws[1]:
            cell.font = Font(bold=True, color=HEADER_TEXT)
            cell.fill = PatternFill("solid", fgColor=HEADER_FILL)
            cell.alignment = Alignment(vertical="center")
        ws.freeze_panes = "A2"

    def _widths(self, ws, widths: list[int]) -> None:
        for i, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = width

    # ── Email ──────────────────────────────────────────────────────────────

    def _patients_of(self, caretaker: User) -> list[User]:
        links = (
            self.db.query(CareLink)
            .filter_by(caretaker_id=caretaker.id, status=CareLinkStatus.ACTIVE)
            .order_by(CareLink.created_at.asc())
            .all()
        )
        return [link.patient for link in links if link.patient]

    def build_email(self, caretaker: User, kind: ReportKind, reports: list[PatientReport]) -> EmailMessage:
        start, end = reports[0].start, reports[0].end
        period = f"{start:%A %d %b %Y}" if kind == ReportKind.DAILY else f"{start:%d %b} – {end:%d %b %Y}"
        msg = EmailMessage()
        msg["Subject"] = f"Eunoia {kind.value} care report · {period}"
        msg["From"] = sender_address()
        msg["To"] = caretaker.email

        lines = [f"Hello {caretaker.name or 'there'},", "", f"Here is the {kind.value} report for {period}.", ""]
        for r in reports:
            name = r.patient.name or r.patient.email
            lines.append(f"• {name}: {r.done} of {r.total} reminders done, {r.missed} missed" if r.total
                         else f"• {name}: no reminders scheduled")
        lines += ["", "Each person's full report is attached as an Excel file.", "",
                  "You can turn these emails off in the Eunoia app: Settings → Email reports.", "", "— Eunoia"]
        msg.set_content("\n".join(lines))
        for r in reports:
            msg.add_attachment(r.content, maintype=XLSX_TYPE[0], subtype=XLSX_TYPE[1], filename=r.filename)
        return msg

    def send(self, msg: EmailMessage) -> None:
        send_email(msg)

    def send_to_caretaker(self, caretaker: User, kind: ReportKind) -> int:
        """Emails this caretaker one report per patient. Returns how many patients were included."""
        patients = self._patients_of(caretaker)
        if not patients:
            return 0
        start, end = report_range(kind, self._now())
        reports = [self.build_patient_report(p, start, end, caretaker) for p in patients]
        self.send(self.build_email(caretaker, kind, reports))
        logger.info("Sent {} report to user_id={} for {} patient(s)", kind.value, caretaker.id, len(reports))
        return len(reports)

    def run(self, kind: ReportKind) -> dict:
        """Scheduler job: every caretaker who switched this report on. One failure doesn't stop the rest."""
        flag = User.email_daily_report if kind == ReportKind.DAILY else User.email_weekly_report
        caretakers = self.db.query(User).filter(flag.is_(True), User.role != UserRole.PATIENT).all()
        sent = skipped = failed = 0
        for caretaker in caretakers:
            try:
                if self.send_to_caretaker(caretaker, kind):
                    sent += 1
                else:
                    skipped += 1  # no patients linked
            except Exception as e:  # noqa: BLE001 - log and continue with the next caretaker
                failed += 1
                self.db.rollback()
                logger.exception("Could not send {} report to user_id={}: {}", kind.value, caretaker.id, e)
        logger.info("{} reports: sent={} skipped={} failed={}", kind.value, sent, skipped, failed)
        return {"sent": sent, "skipped": skipped, "failed": failed}
