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


def _patient_rows(content: bytes, sheet: str) -> list[tuple]:
    """Reminder rows of one patient's sheet (the rows under the "Date | Day | Time ..." header)."""
    ws = load_workbook(BytesIO(content))[sheet]
    rows = list(ws.iter_rows(values_only=True))
    header = next(i for i, row in enumerate(rows) if row and row[0] == "Date")
    return [row for row in rows[header + 1:] if row and row[0]]


def test_daily_report_workbook_has_reminder_status(client, db_session, monkeypatch):
    _, _, _, patient_id = _setup(client, db_session, monkeypatch)
    patient = db_session.get(User, patient_id)
    yesterday = date.today() - timedelta(days=1)
    service = EmailReportService(db_session)

    data = service.collect_all_patient_data([patient], yesterday, yesterday)
    assert (data[0]["total"], data[0]["done"], data[0]["missed"]) == (1, 1, 0)
    assert data[0]["completion_percentage"] == 100

    report = service.build_patients_report(data, yesterday, yesterday)
    assert report.total_patients == 1
    assert report.filename == f"Eunoia_Care_Report_{yesterday:%Y-%m-%d}.xlsx"
    wb = load_workbook(BytesIO(report.content))
    assert wb.sheetnames == ["Overview", "Fatima"]
    rows = _patient_rows(report.content, "Fatima")
    assert rows[0][3] == "Blood pressure tablet"
    assert rows[0][5] == "Done"


def test_weekly_report_marks_unconfirmed_days_missed(client, db_session, monkeypatch):
    _, _, _, patient_id = _setup(client, db_session, monkeypatch)
    patient = db_session.get(User, patient_id)
    start = date.today() - timedelta(days=3)  # reminder exists from 3 days ago
    end = date.today() - timedelta(days=1)
    data = EmailReportService(db_session).collect_all_patient_data([patient], start, end)[0]
    assert data["done"] == 1
    assert data["missed"] == data["total"] - 1 >= 1
    report = EmailReportService(db_session).build_patients_report([data], start, end)
    assert report.filename == f"Eunoia_Care_Report_{start:%Y-%m-%d}_to_{end:%Y-%m-%d}.xlsx"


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
    assert attachments[0].get_filename().startswith("Eunoia_Care_Report_")  # one workbook for all patients
    assert EmailReportService(db_session).run(ReportKind.WEEKLY)["sent"] == 0  # weekly is still off


def test_send_test_report_without_smtp(client, db_session, monkeypatch):
    caretaker_headers, *_ = _setup(client, db_session, monkeypatch)
    monkeypatch.setattr("app.services.email_sender.settings.SMTP_HOST", None)
    response = client.post("/api/v1/users/me/report-emails/send-test", json={"period": "daily"}, headers=caretaker_headers)
    assert response.status_code == 503


def test_send_report_now_validates_the_dates(client, db_session, monkeypatch):
    caretaker_headers, *_ = _setup(client, db_session, monkeypatch)
    today = date.today()

    def send(**body):
        return client.post("/api/v1/users/me/report-emails/send-test", json={"period": "daily", **body}, headers=caretaker_headers)

    assert send(date=str(today + timedelta(days=1))).status_code == 400                       # future day
    assert send(end_date=str(today)).status_code == 400                                       # end without start
    assert send(date=str(today), end_date=str(today - timedelta(days=1))).status_code == 400  # end before start
    assert send(date=str(today - timedelta(days=2)), end_date=str(today + timedelta(days=1))).status_code == 400  # future end
    assert send(date=str(today - timedelta(days=92)), end_date=str(today)).status_code == 400  # 93 days


def test_send_report_now_for_a_date_range(client, db_session, monkeypatch):
    caretaker_headers, _, caretaker_email, _ = _setup(client, db_session, monkeypatch)
    sent = []
    monkeypatch.setattr(EmailReportService, "send", lambda self, msg: sent.append(msg))
    start, end = date.today() - timedelta(days=7), date.today() - timedelta(days=1)

    response = client.post(
        "/api/v1/users/me/report-emails/send-test",
        json={"period": "daily", "date": str(start), "end_date": str(end)},
        headers=caretaker_headers,
    )
    assert response.status_code == 200
    assert response.json()["email"] == caretaker_email
    assert sent[0]["Subject"] == f"Eunoia care report · {start:%d %b} - {end:%d %b %Y}"  # no "daily" for a range
    assert list(sent[0].iter_attachments())[0].get_filename() == (
        f"Eunoia_Care_Report_{start:%Y-%m-%d}_to_{end:%Y-%m-%d}.xlsx"
    )


def test_scheduler_jobs():
    from app.scheduler import build_scheduler

    jobs = {job.id: str(job.trigger) for job in build_scheduler().get_jobs()}
    assert "hour='0'" in jobs["daily_reports"] and "minute='0'" in jobs["daily_reports"]
    assert "day_of_week='mon'" in jobs["weekly_reports"]
