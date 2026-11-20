import uuid
from datetime import date, datetime, time, timedelta

import pytest

from app.models.care_reminder import CareReminder
from app.services.reminder_service import ReminderService


def register_and_login(client, role="user", name="Test Person", password="strong-password-123"):
    email = f"{role}_{uuid.uuid4().hex[:10]}@example.com"
    register = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": password, "role": role},
    )
    assert register.status_code == 200
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    body = login.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["id"], email


def patient_payload(name, **extra):
    """Body for /care/patients/create with a unique email."""
    return {"name": name, "email": f"patient_{uuid.uuid4().hex[:10]}@example.com", "password": "patient-pass-1", **extra}


def link_caretaker(client, patient_headers, caretaker_headers):
    code = client.post("/api/v1/care/link-code", headers=patient_headers)
    assert code.status_code == 200
    link = client.post(
        "/api/v1/care/link",
        json={"code": code.json()["code"], "relationship_type": "Son / Daughter"},
        headers=caretaker_headers,
    )
    assert link.status_code == 200
    return link.json()


@pytest.fixture()
def fixed_now(monkeypatch):
    """Freezes reminder time at today 08:05 (server local time)."""
    now = datetime.combine(date.today(), time(8, 5))
    monkeypatch.setattr(ReminderService, "_now", lambda self: now)
    return now


def make_reminder_old(db_session, reminder_id):
    """Pretend the reminder was created days ago so today's and yesterday's times count."""
    reminder = db_session.get(CareReminder, reminder_id)
    reminder.created_at = datetime.utcnow() - timedelta(days=3)
    db_session.commit()


# ── Roles & linking ──────────────────────────────────────────────────────────

def test_register_with_caretaker_role(client):
    headers, _, _ = register_and_login(client, role="caretaker")
    me = client.get("/api/v1/users/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "caretaker"


def test_register_defaults_to_user_role(client, auth_headers):
    me = client.get("/api/v1/users/me", headers=auth_headers)
    assert me.json()["role"] == "user"


def test_patient_code_links_caretaker(client):
    patient_headers, patient_id, _ = register_and_login(client, name="Fatima")
    caretaker_headers, caretaker_id, _ = register_and_login(client, role="caretaker", name="Hamza")

    link = link_caretaker(client, patient_headers, caretaker_headers)
    assert link["user_id"] == patient_id
    assert link["relationship_type"] == "Son / Daughter"

    patients = client.get("/api/v1/care/patients", headers=caretaker_headers).json()
    assert [p["user_id"] for p in patients] == [patient_id]

    caretakers = client.get("/api/v1/care/caretakers", headers=patient_headers).json()
    assert [c["user_id"] for c in caretakers] == [caretaker_id]


def test_link_code_can_only_be_used_once(client):
    patient_headers, _, _ = register_and_login(client)
    first_headers, _, _ = register_and_login(client, role="caretaker")
    second_headers, _, _ = register_and_login(client, role="caretaker")

    code = client.post("/api/v1/care/link-code", headers=patient_headers).json()["code"]
    assert client.post("/api/v1/care/link", json={"code": code}, headers=first_headers).status_code == 200
    assert client.post("/api/v1/care/link", json={"code": code}, headers=second_headers).status_code == 400


def test_wrong_link_code_is_rejected(client):
    caretaker_headers, _, _ = register_and_login(client, role="caretaker")
    response = client.post("/api/v1/care/link", json={"code": "000000"}, headers=caretaker_headers)
    assert response.status_code == 400


def test_patient_account_cannot_care_for_others(client):
    caretaker_headers, _, _ = register_and_login(client, role="caretaker")
    created = client.post("/api/v1/care/patients/create", json=patient_payload("Fatima"), headers=caretaker_headers)
    joined = client.post("/api/v1/auth/join", json={"code": created.json()["join_code"]["code"]})
    patient_headers = {"Authorization": f"Bearer {joined.json()['access_token']}"}

    assert client.get("/api/v1/care/patients", headers=patient_headers).status_code == 403
    assert client.post("/api/v1/care/link", json={"code": "123456"}, headers=patient_headers).status_code == 403


def test_one_account_can_care_and_be_cared_for(client):
    """Daughter uses Eunoia herself, looks after her father, and her husband looks after her."""
    father_headers, father_id, _ = register_and_login(client, name="Father")
    daughter_headers, daughter_id, _ = register_and_login(client, name="Daughter")
    husband_headers, _, _ = register_and_login(client, name="Husband")

    link_caretaker(client, father_headers, daughter_headers)   # daughter cares for father
    link_caretaker(client, daughter_headers, husband_headers)  # husband cares for daughter

    patients = client.get("/api/v1/care/patients", headers=daughter_headers).json()
    assert [p["user_id"] for p in patients] == [father_id]

    caretakers = client.get("/api/v1/care/caretakers", headers=daughter_headers).json()
    assert [c["name"] for c in caretakers] == ["Husband"]

    husband_view = client.get(f"/api/v1/care/patients/{daughter_id}/overview", headers=husband_headers)
    assert husband_view.status_code == 200


def test_unlinked_caretaker_cannot_see_patient(client):
    _, patient_id, _ = register_and_login(client)
    caretaker_headers, _, _ = register_and_login(client, role="caretaker")

    response = client.get(f"/api/v1/care/patients/{patient_id}/overview", headers=caretaker_headers)
    assert response.status_code == 403


def test_patient_can_remove_caretaker(client):
    patient_headers, patient_id, _ = register_and_login(client)
    caretaker_headers, _, _ = register_and_login(client, role="caretaker")
    link = link_caretaker(client, patient_headers, caretaker_headers)

    removed = client.post("/api/v1/care/links/remove", json={"link_id": link["link_id"]}, headers=patient_headers)
    assert removed.status_code == 200

    overview = client.get(f"/api/v1/care/patients/{patient_id}/overview", headers=caretaker_headers)
    assert overview.status_code == 403


# ── Caretaker-created patient + device join ──────────────────────────────────

def test_caretaker_creates_patient_and_phone_joins_with_code(client):
    caretaker_headers, _, _ = register_and_login(client, role="caretaker")

    created = client.post(
        "/api/v1/care/patients/create",
        json=patient_payload("Fatima Khan", relationship_type="Son / Daughter"),
        headers=caretaker_headers,
    )
    assert created.status_code == 200
    body = created.json()
    assert body["patient"]["role"] == "patient"
    code = body["join_code"]["code"]
    assert len(code) == 6

    joined = client.post("/api/v1/auth/join", json={"code": code})
    assert joined.status_code == 200
    assert joined.json()["role"] == "patient"
    assert joined.json()["id"] == body["patient"]["user_id"]

    # codes are single use
    assert client.post("/api/v1/auth/join", json={"code": code}).status_code == 400

    patient_headers = {"Authorization": f"Bearer {joined.json()['access_token']}"}
    me = client.get("/api/v1/users/me", headers=patient_headers)
    assert me.json()["name"] == "Fatima Khan"

    new_code = client.post(
        f"/api/v1/care/patients/{body['patient']['user_id']}/join-code",
        headers=caretaker_headers,
    )
    assert new_code.status_code == 200


def test_patient_account_signs_in_with_email_and_password(client):
    caretaker_headers, _, _ = register_and_login(client, role="caretaker")
    payload = patient_payload("With Password")
    payload["email"] = payload["email"].upper()  # stored lower-case
    created = client.post("/api/v1/care/patients/create", json=payload, headers=caretaker_headers)
    assert created.status_code == 200, created.text
    patient_id = created.json()["patient"]["user_id"]

    wrong = client.post("/api/v1/auth/login", json={"email": payload["email"].lower(), "password": "anything"})
    assert wrong.status_code == 401
    login = client.post("/api/v1/auth/login", json={"email": payload["email"].lower(), "password": payload["password"]})
    assert login.status_code == 200
    assert login.json()["id"] == patient_id

    # same email twice is refused
    again = client.post("/api/v1/care/patients/create", json={**payload, "email": payload["email"].lower()}, headers=caretaker_headers)
    assert again.status_code == 409


def test_create_patient_requires_email_and_password(client):
    caretaker_headers, _, _ = register_and_login(client, role="caretaker")
    for body in (
        {"name": "A"},
        {"name": "A", "email": "a@example.com"},
        {"name": "A", "email": "not-an-email", "password": "patient-pass-1"},
        {"name": "A", "email": "a@example.com", "password": "123"},
    ):
        response = client.post("/api/v1/care/patients/create", json=body, headers=caretaker_headers)
        assert response.status_code == 422, body


# ── Reminders ────────────────────────────────────────────────────────────────

def create_linked_pair(client):
    patient_headers, patient_id, _ = register_and_login(client, name="Fatima")
    caretaker_headers, _, _ = register_and_login(client, role="caretaker", name="Hamza")
    link_caretaker(client, patient_headers, caretaker_headers)
    return patient_headers, patient_id, caretaker_headers


def create_reminder(client, caretaker_headers, patient_id, at="08:00:00", **extra):
    response = client.post(
        "/api/v1/reminders/create",
        json={"patient_id": patient_id, "title": "Blood pressure tablet", "time_of_day": at, **extra},
        headers=caretaker_headers,
    )
    assert response.status_code == 200
    return response.json()


def test_caretaker_creates_and_lists_reminders(client):
    _, patient_id, caretaker_headers = create_linked_pair(client)
    reminder = create_reminder(client, caretaker_headers, patient_id, details="1 white tablet")
    assert reminder["repeat_days"] == [0, 1, 2, 3, 4, 5, 6]
    assert reminder["has_voice"] is False

    listed = client.get(f"/api/v1/reminders/?patient_id={patient_id}", headers=caretaker_headers).json()
    assert [r["id"] for r in listed] == [reminder["id"]]


def test_unlinked_caretaker_cannot_create_reminder(client):
    _, patient_id, _ = register_and_login(client)
    stranger_headers, _, _ = register_and_login(client, role="caretaker")
    response = client.post(
        "/api/v1/reminders/create",
        json={"patient_id": patient_id, "title": "x", "time_of_day": "08:00:00"},
        headers=stranger_headers,
    )
    assert response.status_code == 403


def test_reminder_rejects_bad_days(client):
    _, patient_id, caretaker_headers = create_linked_pair(client)
    response = client.post(
        "/api/v1/reminders/create",
        json={"patient_id": patient_id, "title": "x", "time_of_day": "08:00:00", "repeat_days": [7]},
        headers=caretaker_headers,
    )
    assert response.status_code == 422


def test_patient_confirms_reminder(client, db_session, fixed_now):
    patient_headers, patient_id, caretaker_headers = create_linked_pair(client)
    reminder = create_reminder(client, caretaker_headers, patient_id)
    make_reminder_old(db_session, reminder["id"])

    schedule = client.get("/api/v1/reminders/schedule", headers=patient_headers).json()
    assert len(schedule) == 1
    assert schedule[0]["status"] == "due"
    assert schedule[0]["created_by_name"] == "Hamza"

    taken = client.post(
        f"/api/v1/reminders/{reminder['id']}/respond",
        json={"scheduled_for": schedule[0]["scheduled_for"], "action": "taken"},
        headers=patient_headers,
    )
    assert taken.status_code == 200
    assert taken.json()["status"] == "done"

    overview = client.get(f"/api/v1/care/patients/{patient_id}/overview", headers=caretaker_headers).json()
    assert overview["reminders_done"] == 1
    assert overview["reminders_total"] == 1


def test_snooze_hides_reminder_for_ten_minutes(client, db_session, fixed_now):
    patient_headers, patient_id, caretaker_headers = create_linked_pair(client)
    reminder = create_reminder(client, caretaker_headers, patient_id)
    make_reminder_old(db_session, reminder["id"])
    scheduled_for = datetime.combine(fixed_now.date(), time(8, 0)).isoformat()

    snoozed = client.post(
        f"/api/v1/reminders/{reminder['id']}/respond",
        json={"scheduled_for": scheduled_for, "action": "snooze"},
        headers=patient_headers,
    )
    assert snoozed.json()["status"] == "snoozed"


def test_snoozed_occurrence_reports_when_it_rings_again(client, db_session, fixed_now):
    patient_headers, patient_id, caretaker_headers = create_linked_pair(client)
    reminder = create_reminder(client, caretaker_headers, patient_id)
    make_reminder_old(db_session, reminder["id"])
    scheduled_for = datetime.combine(fixed_now.date(), time(8, 0)).isoformat()

    client.post(
        f"/api/v1/reminders/{reminder['id']}/respond",
        json={"scheduled_for": scheduled_for, "action": "snooze"},
        headers=patient_headers,
    )
    schedule = client.get("/api/v1/reminders/schedule", headers=patient_headers).json()
    assert schedule[0]["status"] == "snoozed"
    assert datetime.fromisoformat(schedule[0]["snoozed_until"]) == fixed_now + timedelta(minutes=10)


def test_done_is_only_for_that_day(client, db_session, fixed_now):
    """A daily reminder marked done today starts fresh tomorrow."""
    patient_headers, patient_id, caretaker_headers = create_linked_pair(client)
    reminder = create_reminder(client, caretaker_headers, patient_id)
    make_reminder_old(db_session, reminder["id"])

    today = client.get("/api/v1/reminders/schedule", headers=patient_headers).json()
    client.post(
        f"/api/v1/reminders/{reminder['id']}/respond",
        json={"scheduled_for": today[0]["scheduled_for"], "action": "taken"},
        headers=patient_headers,
    )
    assert client.get("/api/v1/reminders/schedule", headers=patient_headers).json()[0]["status"] == "done"

    tomorrow = (fixed_now.date() + timedelta(days=1)).isoformat()
    next_day = client.get(f"/api/v1/reminders/schedule?day={tomorrow}", headers=patient_headers).json()
    assert len(next_day) == 1
    assert next_day[0]["status"] == "upcoming"
    assert next_day[0]["responded_at"] is None


def test_missed_reminder_can_still_be_marked_done(client, db_session, monkeypatch):
    patient_headers, patient_id, caretaker_headers = create_linked_pair(client)
    reminder = create_reminder(client, caretaker_headers, patient_id, alert_after_minutes=30)
    make_reminder_old(db_session, reminder["id"])
    late = datetime.combine(date.today(), time(9, 0))
    monkeypatch.setattr(ReminderService, "_now", lambda self: late)

    schedule = client.get("/api/v1/reminders/schedule", headers=patient_headers).json()
    assert schedule[0]["status"] == "missed"

    taken = client.post(
        f"/api/v1/reminders/{reminder['id']}/respond",
        json={"scheduled_for": schedule[0]["scheduled_for"], "action": "taken"},
        headers=patient_headers,
    )
    assert taken.status_code == 200
    assert taken.json()["status"] == "done"

    # reading the schedule again must not flip it back to missed
    again = client.get("/api/v1/reminders/schedule", headers=patient_headers).json()
    assert again[0]["status"] == "done"


def test_respond_at_wrong_time_is_rejected(client, db_session, fixed_now):
    patient_headers, patient_id, caretaker_headers = create_linked_pair(client)
    reminder = create_reminder(client, caretaker_headers, patient_id)
    make_reminder_old(db_session, reminder["id"])

    response = client.post(
        f"/api/v1/reminders/{reminder['id']}/respond",
        json={"scheduled_for": datetime.combine(fixed_now.date(), time(9, 30)).isoformat(), "action": "taken"},
        headers=patient_headers,
    )
    assert response.status_code == 400


def test_missed_reminder_raises_one_alert_per_occurrence(client, db_session, monkeypatch):
    patient_headers, patient_id, caretaker_headers = create_linked_pair(client)
    reminder = create_reminder(client, caretaker_headers, patient_id, alert_after_minutes=30)
    make_reminder_old(db_session, reminder["id"])

    late = datetime.combine(date.today(), time(9, 0))
    monkeypatch.setattr(ReminderService, "_now", lambda self: late)

    alerts = client.get(f"/api/v1/alerts/?patient_id={patient_id}", headers=caretaker_headers).json()
    missed = [a for a in alerts if a["alert_type"] == "missed_reminder"]
    # yesterday 08:00 and today 08:00 were both never confirmed
    assert len(missed) == 2
    assert "Blood pressure tablet" in missed[0]["message"]

    again = client.get(f"/api/v1/alerts/?patient_id={patient_id}", headers=caretaker_headers).json()
    assert len(again) == 2  # no duplicates

    schedule = client.get("/api/v1/reminders/schedule", headers=patient_headers).json()
    assert schedule[0]["status"] == "missed"

    handled = client.post("/api/v1/alerts/handle", json={"alert_id": missed[0]["id"]}, headers=caretaker_headers)
    assert handled.status_code == 200
    assert handled.json()["handled_at"] is not None

    open_alerts = client.get(f"/api/v1/alerts/?patient_id={patient_id}&only_open=true", headers=caretaker_headers).json()
    assert len(open_alerts) == 1


def test_reminder_created_today_is_not_missed_for_earlier_time(client, monkeypatch):
    patient_headers, patient_id, caretaker_headers = create_linked_pair(client)
    # created "now"; its 00:01 time today already passed before it existed
    create_reminder(client, caretaker_headers, patient_id, at="00:01:00")
    monkeypatch.setattr(ReminderService, "_now", lambda self: datetime.now())

    alerts = client.get(f"/api/v1/alerts/?patient_id={patient_id}", headers=caretaker_headers).json()
    assert alerts == []


def test_delete_reminder(client):
    _, patient_id, caretaker_headers = create_linked_pair(client)
    reminder = create_reminder(client, caretaker_headers, patient_id)
    deleted = client.post("/api/v1/reminders/delete", json={"reminder_id": reminder["id"]}, headers=caretaker_headers)
    assert deleted.status_code == 200
    listed = client.get(f"/api/v1/reminders/?patient_id={patient_id}", headers=caretaker_headers).json()
    assert listed == []


def test_user_can_manage_own_reminders(client, auth_headers):
    me = client.get("/api/v1/users/me", headers=auth_headers).json()
    response = client.post(
        "/api/v1/reminders/create",
        json={"patient_id": me["id"], "title": "Gym", "time_of_day": "18:00:00", "repeat_days": [0, 2, 4]},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["repeat_days"] == [0, 2, 4]


# ── Help button & alerts ─────────────────────────────────────────────────────

def test_help_button_alerts_caretakers(client):
    patient_headers, patient_id, caretaker_headers = create_linked_pair(client)

    help_response = client.post("/api/v1/care/help", headers=patient_headers)
    assert help_response.status_code == 200
    body = help_response.json()
    assert body["alert"]["alert_type"] == "help_requested"
    assert [c["name"] for c in body["caretakers"]] == ["Hamza"]

    alerts = client.get(f"/api/v1/alerts/?patient_id={patient_id}", headers=caretaker_headers).json()
    assert alerts[0]["alert_type"] == "help_requested"

    overview = client.get(f"/api/v1/care/patients/{patient_id}/overview", headers=caretaker_headers).json()
    assert overview["open_alerts"] == 1


def test_other_caretaker_cannot_handle_alert(client):
    patient_headers, _, _ = create_linked_pair(client)
    stranger_headers, _, _ = register_and_login(client, role="caretaker")
    alert_id = client.post("/api/v1/care/help", headers=patient_headers).json()["alert"]["id"]

    response = client.post("/api/v1/alerts/handle", json={"alert_id": alert_id}, headers=stranger_headers)
    assert response.status_code == 403


# ── Memories added by a caretaker ────────────────────────────────────────────

def test_caretaker_adds_memory_for_patient(client):
    patient_headers, patient_id, caretaker_headers = create_linked_pair(client)
    caretaker_id = client.get("/api/v1/users/me", headers=caretaker_headers).json()["id"]

    added = client.post(
        f"/api/v1/care/patients/{patient_id}/memories",
        json={"content": "Your grandson Ali visits every Sunday after lunch."},
        headers=caretaker_headers,
    )
    assert added.status_code == 200
    assert added.json()["added_by_user_id"] == caretaker_id

    memories = client.get(f"/api/v1/care/patients/{patient_id}/memories", headers=caretaker_headers).json()
    assert memories[0]["content"].startswith("Your grandson Ali")

    overview = client.get(f"/api/v1/care/patients/{patient_id}/overview", headers=caretaker_headers).json()
    assert overview["recent_memories"][0]["added_by_user_id"] == caretaker_id
    assert overview["last_active_at"] is not None


# ── Settings: profile & password ─────────────────────────────────────────────

def test_update_profile_name(client, auth_headers):
    updated = client.post("/api/v1/users/me/update", json={"name": "New Name"}, headers=auth_headers)
    assert updated.status_code == 200
    assert updated.json()["name"] == "New Name"


def test_change_password(client):
    headers, _, email = register_and_login(client, password="old-password-1")

    wrong = client.post(
        "/api/v1/users/me/change-password",
        json={"current_password": "not-it", "new_password": "new-password-1"},
        headers=headers,
    )
    assert wrong.status_code == 400

    ok = client.post(
        "/api/v1/users/me/change-password",
        json={"current_password": "old-password-1", "new_password": "new-password-1"},
        headers=headers,
    )
    assert ok.status_code == 200

    login = client.post("/api/v1/auth/login", json={"email": email, "password": "new-password-1"})
    assert login.status_code == 200
