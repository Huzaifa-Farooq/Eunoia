from datetime import date, datetime, time, timedelta
from io import BytesIO

from openpyxl import load_workbook

from app.models.user import User
from app.services.email_report_service import EmailReportService, ReportKind, report_range
from app.services.reminder_service import ReminderService
from tests.test_care import link_caretaker, make_reminder_old, register_and_login


def _setup(client, db_session, monkeypatch):
    """Caretaker linked to a patient with one daily 8:00 reminder; yesterday's was confirmed."""
    patient_headers, patient_id, _ = register_and_login(client, name="Fatima")
    caretaker_headers, caretaker_id, caretaker_email = register_and_login(client, role="caretaker", name="Hamza")
    link_caretaker(client, patient_headers, caretaker_headers)
    reminder = client.post(
        "/api/v1/reminders/create",
        json={"patient_id": patient_id, "title": "Blood pressure tablet", "time_of_day": "08:00:00"},
        headers=caretaker_headers,
    ).json()
    make_reminder_old(db_session, reminder["id"])

    yesterday = date.today() - timedelta(days=1)
    monkeypatch.setattr(ReminderService, "_now", lambda self: datetime.combine(yesterday, time(8, 5)))
    client.post(
        f"/api/v1/reminders/{reminder['id']}/respond",
        json={"scheduled_for": datetime.combine(yesterday, time(8, 0)).isoformat(), "action": "taken"},
        headers=patient_headers,
    )
    midnight = datetime.combine(date.today(), time(0, 0))
    monkeypatch.setattr(ReminderService, "_now", lambda self: midnight)
    monkeypatch.setattr(EmailReportService, "_now", lambda self: midnight)
    return caretaker_headers, caretaker_id, caretaker_email, patient_id


def test_report_range():
    monday = datetime(2026, 11, 23, 0, 0)
    assert report_range(ReportKind.DAILY, monday) == (date(2026, 11, 22), date(2026, 11, 22))
    assert report_range(ReportKind.WEEKLY, monday) == (date(2026, 11, 16), date(2026, 11, 22))


def test_settings_toggle(client):
    headers, _, _ = register_and_login(client, role="caretaker")
    assert client.get("/api/v1/users/me", headers=headers).json()["email_daily_report"] is False
    updated = client.post("/api/v1/users/me/report-emails", json={"daily": True}, headers=headers).json()
    assert updated["email_daily_report"] is True
    assert updated["email_weekly_report"] is False


def test_daily_report_workbook_has_reminder_status(client, db_session, monkeypatch):
    _, caretaker_id, _, patient_id = _setup(client, db_session, monkeypatch)
    patient = db_session.get(User, patient_id)
    caretaker = db_session.get(User, caretaker_id)
    yesterday = date.today() - timedelta(days=1)

    report = EmailReportService(db_session).build_patient_report(patient, yesterday, yesterday, caretaker)
    assert (report.total, report.done, report.missed) == (1, 1, 0)

    wb = load_workbook(BytesIO(report.content))
    assert wb.sheetnames == ["Summary", "Reminders", "Reminder setup"]
    rows = list(wb["Reminders"].iter_rows(min_row=2, values_only=True))
    assert rows[0][3] == "Blood pressure tablet"
    assert rows[0][5] == "Done"
    assert list(wb["Reminder setup"].iter_rows(min_row=2, values_only=True))[0][3] == "Every day"


def test_weekly_report_marks_unconfirmed_days_missed(client, db_session, monkeypatch):
    _, caretaker_id, _, patient_id = _setup(client, db_session, monkeypatch)
    patient = db_session.get(User, patient_id)
    caretaker = db_session.get(User, caretaker_id)
    start = date.today() - timedelta(days=3)  # reminder exists from 3 days ago
    report = EmailReportService(db_session).build_patient_report(patient, start, date.today() - timedelta(days=1), caretaker)
    assert report.done == 1
    assert report.missed == report.total - 1 >= 1


def test_run_only_emails_caretakers_who_opted_in(client, db_session, monkeypatch):
    caretaker_headers, caretaker_id, caretaker_email, _ = _setup(client, db_session, monkeypatch)
    other_headers, _, _ = register_and_login(client, role="caretaker")  # opted in but no patients
    client.post("/api/v1/users/me/report-emails", json={"daily": True}, headers=other_headers)

    sent = []
    monkeypatch.setattr(EmailReportService, "send", lambda self, msg: sent.append(msg))

    assert EmailReportService(db_session).run(ReportKind.DAILY)["sent"] == 0  # Hamza hasn't opted in
    client.post("/api/v1/users/me/report-emails", json={"daily": True}, headers=caretaker_headers)

    result = EmailReportService(db_session).run(ReportKind.DAILY)
    assert result["sent"] == 1
    mine = [m for m in sent if m["To"] == caretaker_email]
    assert len(mine) == 1
    attachments = list(mine[0].iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_filename().startswith("Fatima_")
    assert EmailReportService(db_session).run(ReportKind.WEEKLY)["sent"] == 0  # weekly is still off


def test_send_test_report_without_smtp(client, db_session, monkeypatch):
    caretaker_headers, *_ = _setup(client, db_session, monkeypatch)
    monkeypatch.setattr("app.services.email_sender.settings.SMTP_HOST", None)
    response = client.post("/api/v1/users/me/report-emails/send-test", json={"period": "daily"}, headers=caretaker_headers)
    assert response.status_code == 503


def test_scheduler_jobs():
    from app.scheduler import build_scheduler

    jobs = {job.id: str(job.trigger) for job in build_scheduler().get_jobs()}
    assert "hour='0'" in jobs["daily_reports"] and "minute='0'" in jobs["daily_reports"]
    assert "day_of_week='mon'" in jobs["weekly_reports"]
