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
import pandas as pd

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
MAX_REPORT_RANGE_DAYS = 92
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


@dataclass
class CombinedPatientReport:
    start: date
    end: date
    filename: str
    content: bytes
    total_patients: int


def report_range(kind: ReportKind, now: datetime) -> tuple[date, date]:
    """The finished period a report covers: yesterday, or last Monday-Sunday."""
    today = now.date()
    if kind == ReportKind.DAILY:
        day = today - timedelta(days=1)
        return day, day
    this_monday = today - timedelta(days=today.weekday())
    return this_monday - timedelta(days=7), this_monday - timedelta(days=1)


def report_range_for(kind: ReportKind, day: date) -> tuple[date, date]:
    """The report covering a chosen date: that day, or the Monday-Sunday week it falls in."""
    if kind == ReportKind.DAILY:
        return day, day
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)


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

    def collect_all_patient_data(self, patients, start, end):

        today = self._now().date()
        data = []

        for patient in patients:

            patient_data = {
                "patient_id": patient.id,
                "patient_name": patient.name or patient.email,
                "date": [],
                "day": [],
                "time": [],
                "reminder": [],
                "details": [],
                "status": [],
                "confirmed_at": [],
                "set_by": []
            }

            for i in range((end - start).days + 1):
                day = start + timedelta(days=i)

                if day > today:
                    break

                for occ in self.reminders.day_schedule(patient.id, day):

                    status = _status_label(occ.status, day, today)

                    patient_data["date"].append(day)
                    patient_data["day"].append(DAY_NAMES[day.weekday()])
                    patient_data["time"].append(_fmt_time(occ.scheduled_for))
                    patient_data["reminder"].append(occ.title)
                    patient_data["details"].append(occ.details or "")
                    patient_data["status"].append(status)
                    patient_data["confirmed_at"].append(
                        _fmt_time(occ.responded_at) if status == "Done" else ""
                    )
                    patient_data["set_by"].append(
                        occ.created_by_name or ""
                    )

            # Calculate after collecting all reminder occurrences
            statuses = patient_data["status"]

            total = len(statuses)
            done = statuses.count("Done")
            missed = statuses.count("Missed")
            pending = total - done - missed

            patient_data.update({
                "total": total,
                "done": done,
                "missed": missed,
                "pending": pending,
                "completion_percentage": (
                    round(done / total * 100, 2) if total else 0
                )
            })

            data.append(patient_data)

        return data

    def build_patients_report(
        self,
        patients_data: list,
        start: date,
        end: date
    ) -> CombinedPatientReport:

        df = pd.DataFrame(patients_data)

        wb = Workbook()

        # --------------------------------------------------
        # 1. OVERVIEW SHEET
        # --------------------------------------------------

        ws = wb.active
        ws.title = "Overview"

        period = (
            start.strftime("%d %b %Y")
            if start == end
            else f"{start:%d %b %Y} - {end:%d %b %Y}"
        )

        ws.append(["Eunoia Care Report"])
        ws["A1"].font = Font(bold=True, size=16)

        ws.append(["Report Period", period])
        ws.append([
            "Generated",
            self._now().strftime("%d %b %Y, %I:%M %p")
        ])

        ws.append([])

        overview_headers = [
            "Patient ID",
            "Patient Name",
            "Total Reminders",
            "Completed",
            "Missed",
            "Pending",
            "Completion %"
        ]

        ws.append(overview_headers)

        # Style overview headers (row 5)
        for cell in ws[5]:
            cell.font = Font(bold=True, color=HEADER_TEXT)
            cell.fill = PatternFill("solid", fgColor=HEADER_FILL)
            cell.alignment = Alignment(vertical="center")

        # Overall totals
        total_reminders = int(df["total"].sum()) if not df.empty else 0
        total_done = int(df["done"].sum()) if not df.empty else 0
        total_missed = int(df["missed"].sum()) if not df.empty else 0
        total_pending = int(df["pending"].sum()) if not df.empty else 0

        # Add one row per patient
        for _, patient in df.iterrows():

            ws.append([
                patient["patient_id"],
                patient["patient_name"],
                int(patient["total"]),
                int(patient["done"]),
                int(patient["missed"]),
                int(patient["pending"]),
                f'{patient["completion_percentage"]}%'
            ])

        # Add overall totals row
        if not df.empty:
            ws.append([
                "",
                "TOTAL",
                total_reminders,
                total_done,
                total_missed,
                total_pending,
                (
                    f"{round(total_done / total_reminders * 100, 2)}%"
                    if total_reminders else "0%"
                )
            ])

            for cell in ws[ws.max_row]:
                cell.font = Font(bold=True)
                cell.fill = PatternFill("solid", fgColor="DCE6F1")

        self._widths(ws, [14, 25, 18, 15, 15, 15, 18])

        ws.freeze_panes = "A6"
        ws.auto_filter.ref = f"A5:G{ws.max_row - 1 if not df.empty else 5}"

        # --------------------------------------------------
        # 2. INDIVIDUAL PATIENT SHEETS
        # --------------------------------------------------

        used_sheet_names = {"Overview"}

        for _, patient in df.iterrows():

            patient_name = str(patient["patient_name"])

            # Excel sheet names:
            # - Maximum 31 characters
            # - Cannot contain: \ / * ? : [ ]
            safe_name = re.sub(
                r'[\\/*?:\[\]]',
                '',
                patient_name
            ).strip()

            safe_name = safe_name[:31] or f"Patient_{patient['patient_id']}"

            # Ensure unique worksheet names
            sheet_name = safe_name
            counter = 1

            while sheet_name in used_sheet_names:
                suffix = f"_{counter}"
                sheet_name = safe_name[:31 - len(suffix)] + suffix
                counter += 1

            used_sheet_names.add(sheet_name)

            patient_ws = wb.create_sheet(sheet_name)

            # Patient heading
            patient_ws.append([f"Patient Report - {patient_name}"])
            patient_ws["A1"].font = Font(bold=True, size=16)

            patient_ws.append(["Patient ID", patient["patient_id"]])
            patient_ws.append(["Report Period", period])
            patient_ws.append([])

            # Patient summary
            summary_headers = [
                "Total Reminders",
                "Completed",
                "Missed",
                "Pending",
                "Completion %"
            ]

            patient_ws.append(summary_headers)

            for cell in patient_ws[5]:
                cell.font = Font(bold=True, color=HEADER_TEXT)
                cell.fill = PatternFill("solid", fgColor=HEADER_FILL)

            patient_ws.append([
                int(patient["total"]),
                int(patient["done"]),
                int(patient["missed"]),
                int(patient["pending"]),
                f'{patient["completion_percentage"]}%'
            ])

            patient_ws.append([])

            # Reminder details table
            headers = [
                "Date",
                "Day",
                "Time",
                "Reminder",
                "Details",
                "Status",
                "Confirmed At",
                "Set By"
            ]

            patient_ws.append(headers)

            header_row = patient_ws.max_row

            for cell in patient_ws[header_row]:
                cell.font = Font(bold=True, color=HEADER_TEXT)
                cell.fill = PatternFill("solid", fgColor=HEADER_FILL)
                cell.alignment = Alignment(vertical="center")

            reminders = patient["reminder"]

            if not reminders:
                patient_ws.append([
                    "No reminders scheduled in this period."
                ])

            else:
                for i in range(len(reminders)):

                    day = patient["date"][i]

                    patient_ws.append([
                        day.strftime("%d %b %Y"),
                        patient["day"][i],
                        patient["time"][i],
                        patient["reminder"][i],
                        patient["details"][i],
                        patient["status"][i],
                        patient["confirmed_at"][i],
                        patient["set_by"][i]
                    ])

                    # Apply status color
                    status = patient["status"][i]
                    fill = STATUS_FILLS.get(status)

                    if fill:
                        patient_ws.cell(
                            row=patient_ws.max_row,
                            column=6
                        ).fill = PatternFill(
                            "solid",
                            fgColor=fill
                        )

            self._widths(
                patient_ws,
                [16, 12, 12, 30, 35, 22, 16, 22]
            )

            patient_ws.freeze_panes = f"A{header_row + 1}"
            patient_ws.auto_filter.ref = (
                f"A{header_row}:H{patient_ws.max_row}"
                if reminders else f"A{header_row}:H{header_row}"
            )

        # --------------------------------------------------
        # 3. SAVE WORKBOOK
        # --------------------------------------------------

        buffer = BytesIO()
        wb.save(buffer)

        filename = (
            f"Eunoia_Care_Report_{start:%Y-%m-%d}.xlsx"
            if start == end
            else (
                f"Eunoia_Care_Report_{start:%Y-%m-%d}"
                f"_to_{end:%Y-%m-%d}.xlsx"
            )
        )

        return CombinedPatientReport(
            start=start,
            end=end,
            filename=filename,
            content=buffer.getvalue(),
            total_patients=len(patients_data),
        )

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

    def build_email(
            self, caretaker: User, kind: ReportKind, report: CombinedPatientReport,
            custom_range: bool = False
            ) -> EmailMessage:
        start, end = report.start, report.end
        period = f"{start:%A %d %b %Y}" if start == end else f"{start:%d %b} - {end:%d %b %Y}"
        label = "" if custom_range else f"{kind.value} "
        msg = EmailMessage()
        msg["Subject"] = f"Eunoia {label}care report · {period}"
        msg["From"] = sender_address()
        msg["To"] = caretaker.email

        lines = [
            f"Hello {caretaker.name or 'there'},",
            "",
            f"Here is your {kind.value} care report for {period}.",
            "",
            "The attached Excel workbook contains:",
            "- An overview of all patients.",
            "- A separate detailed reminder sheet for each patient.",
            "",
            "You can turn these emails off in the Eunoia app:",
            "Settings → Email reports.",
        ]
        msg.set_content("\n".join(lines))
        msg.add_attachment(report.content, maintype=XLSX_TYPE[0], subtype=XLSX_TYPE[1], filename=report.filename)
        return msg

    def send(self, msg: EmailMessage) -> None:
        send_email(msg)

    def send_to_caretaker(
        self, caretaker: User, kind: ReportKind, day: date | None = None, end_date: date | None = None
        ) -> int:
        """Emails this caretaker. Returns how many patients were included.

        With `day` and `end_date` both set, the report covers that custom range instead of a day/week."""
        patients = self._patients_of(caretaker)
        if not patients:
            return 0
        custom_range = day is not None and end_date is not None
        if custom_range:
            start, end = day, end_date
        elif day is None:
            start, end = report_range(kind, self._now())
        else:
            start, end = report_range_for(kind, day)

        patients_data = self.collect_all_patient_data(patients, start, end)
        report = self.build_patients_report(patients_data, start, end)

        with open(f"report_{caretaker.id}_{kind.value}.xlsx", "wb") as f:
            f.write(report.content)

        self.send(self.build_email(caretaker, kind, report, custom_range=custom_range))
        logger.info("Sent {} report to user_id={} for {} patient(s)", kind.value, caretaker.id, len(patients_data))
        return len(patients_data)

    def run(self, kind: ReportKind) -> dict:
        """Scheduler job: every caretaker who switched this report on. One failure doesn't stop the rest."""
        flag = User.email_daily_report if kind == ReportKind.DAILY else User.email_weekly_report
        caretakers = self.db.query(User).filter(flag.is_(True), User.role != UserRole.PATIENT).all()
        print(len(caretakers))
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
