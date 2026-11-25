from app.models.message import AuthorType, Message
from tests.test_care import link_caretaker, make_reminder_old, register_and_login


def _make_event(db_session, user_id, when, status="not_started", added_by_user_id=None):
    from app.repositories.conversation_repository import ConversationRepository

    convo = ConversationRepository(db_session).get_or_create_by_user_id(user_id)
    message = Message(
        conversation_id=convo.id,
        author_type=AuthorType.USER,
        content="Dentist at 5",
        intent="memorize",
        action_date_start=when,
        action_date_source="extracted",
        status=status,
        added_by_user_id=added_by_user_id,
    )
    db_session.add(message)
    db_session.commit()
    return message.id


def test_reminder_list_without_patient_id_has_no_permanent_status(client):
    headers, user_id, _ = register_and_login(client)
    created = client.post(
        "/api/v1/reminders/create",
        json={"patient_id": user_id, "title": "Tablet", "time_of_day": "08:00:00", "repeat_days": [0, 1, 2, 3, 4, 5, 6]},
        headers=headers,
    )
    assert created.status_code == 200
    assert "status" not in created.json()

    listed = client.get("/api/v1/reminders/", headers=headers)
    assert listed.status_code == 200
    assert [r["id"] for r in listed.json()] == [created.json()["id"]]

    # the old "mark the whole reminder completed forever" endpoint is gone
    gone = client.post(f"/api/v1/reminders/{created.json()['id']}/status", json={"status": "completed"}, headers=headers)
    assert gone.status_code in (404, 405)


def test_message_status_owner_caretaker_and_stranger(client, db_session):
    from datetime import datetime

    patient_headers, patient_id, _ = register_and_login(client)
    message_id = _make_event(db_session, patient_id, datetime.now())

    ok = client.post("/api/v1/messages/status", json={"message_id": message_id, "status": "completed"}, headers=patient_headers)
    assert ok.status_code == 200
    assert ok.json()["status"] == "completed"

    stranger_headers, _, _ = register_and_login(client)
    denied = client.post("/api/v1/messages/status", json={"message_id": message_id, "status": "not_started"}, headers=stranger_headers)
    assert denied.status_code == 403

    caretaker_headers, caretaker_id, _ = register_and_login(client, role="caretaker")
    link_caretaker(client, patient_headers, caretaker_headers)
    # a linked caretaker only changes the memories they added themselves
    not_theirs = client.post("/api/v1/messages/status", json={"message_id": message_id, "status": "in_progress"}, headers=caretaker_headers)
    assert not_theirs.status_code == 403
    added_by_them = _make_event(db_session, patient_id, datetime.now(), added_by_user_id=caretaker_id)
    allowed = client.post("/api/v1/messages/status", json={"message_id": added_by_them, "status": "in_progress"}, headers=caretaker_headers)
    assert allowed.status_code == 200


def test_reports_count_events_and_reminders(client, db_session):
    from datetime import datetime, timedelta

    headers, user_id, _ = register_and_login(client)
    now = datetime.now()
    _make_event(db_session, user_id, now, status="completed")
    _make_event(db_session, user_id, now, status="in_progress")
    _make_event(db_session, user_id, now - timedelta(days=40))  # outside this month

    created = client.post(
        "/api/v1/reminders/create",
        json={"patient_id": user_id, "title": "Tablet", "time_of_day": "00:00:00", "repeat_days": [0, 1, 2, 3, 4, 5, 6]},
        headers=headers,
    )
    make_reminder_old(db_session, created.json()["id"])

    for period, days in (("daily", 1), ("weekly", 7)):
        report = client.get(f"/api/v1/reports/?period={period}", headers=headers)
        assert report.status_code == 200, report.text
        body = report.json()
        assert len(body["days"]) == days
        assert body["events"]["total"] == 2
        assert body["events"]["completed"] == 1
        assert body["events"]["in_progress"] == 1
        assert body["reminders"]["total"] >= 1

    monthly = client.get("/api/v1/reports/?period=monthly&offset=-1", headers=headers)
    assert monthly.status_code == 200

    stranger_headers, _, _ = register_and_login(client)
    denied = client.get(f"/api/v1/reports/?patient_id={user_id}", headers=stranger_headers)
    assert denied.status_code == 403


def test_recall_prompt_includes_status_and_past_flag():
    from app.services.response_generator_service import ResponseGenerator

    match = {
        "metadata": {
            "memory_text": "Dentist on 3 May",
            "created_at": "2026-04-01T10:00:00",
            "action_date_start": "2020-05-03T00:00:00",
            "action_date_end": "2020-05-03T23:59:59",
            "action_date_source": "extracted",
            "status": "in_progress",
        }
    }
    item = ResponseGenerator._memory_to_dict(object.__new__(ResponseGenerator), match, include_saved=False)
    assert item["status"] == "In progress"
    assert item["event_is_past"] is True


def test_memorize_past_event_reply_mentions_status(client, auth_headers):
    convo = client.post("/api/v1/conversations/create", headers=auth_headers).json()
    response = client.post(
        "/api/v1/messages/create",
        data={"conversation_id": convo["id"], "operation": "memorize", "content": "I went to the dentist yesterday"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert "Status: Not started." in body["content"]
    memory = body["referenced_memories"][0]
    assert memory["status"] == "not_started"
    if memory["is_past_event"]:
        assert "already passed" in body["content"]
