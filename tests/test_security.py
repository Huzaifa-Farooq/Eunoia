from tests.test_care import patient_payload
import os
import uuid

import pytest

import app.services.conversation_service as conversation_service_module
import app.services.filestorage_service as filestorage_module
from app.models.message import AuthorType, Message
from app.services.filestorage_service import FileStorageService


def register_and_login(client, role="user"):
    email = f"{role}_{uuid.uuid4().hex[:10]}@example.com"
    password = "strong-password-123"
    client.post("/api/v1/auth/register", json={"name": "Someone", "email": email, "password": password, "role": role})
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    conversation_id = client.post("/api/v1/conversations/create", headers=headers).json()["id"]
    return headers, conversation_id


@pytest.fixture()
def no_memory_service(monkeypatch):
    class NoopMemoryService:
        def __init__(self, db):
            pass

        def delete_memory(self, message_id):
            pass

    monkeypatch.setattr(conversation_service_module, "MemoryService", NoopMemoryService)


# ── Conversation delete ──────────────────────────────────────────────────────

def test_cannot_delete_someone_elses_conversation(client, no_memory_service):
    victim_headers, victim_conversation = register_and_login(client)
    attacker_headers, attacker_conversation = register_and_login(client)

    # own conversation in the query string, someone else's in the body
    response = client.post(
        f"/api/v1/conversations/delete?conversation_id={attacker_conversation}",
        json={"conversation_id": victim_conversation},
        headers=attacker_headers,
    )

    assert response.status_code == 403
    assert client.get(f"/api/v1/conversations/{victim_conversation}", headers=victim_headers).status_code == 200


def test_owner_can_delete_own_conversation(client, no_memory_service):
    headers, conversation_id = register_and_login(client)

    response = client.post("/api/v1/conversations/delete", json={"conversation_id": conversation_id}, headers=headers)

    assert response.status_code == 200
    assert client.get(f"/api/v1/conversations/{conversation_id}", headers=headers).status_code == 403


# ── Uploaded file names ──────────────────────────────────────────────────────

def test_upload_name_cannot_leave_storage_folder(tmp_path, monkeypatch):
    storage = tmp_path / "audio"
    monkeypatch.setattr(filestorage_module.settings, "FILE_STORAGE_PATH", str(storage))

    path = FileStorageService().save_file(b"data", "../../evil.wav")

    assert os.path.dirname(path) == str(storage)
    assert path.endswith(".wav")
    assert not (tmp_path / "evil.wav").exists()


def test_same_upload_name_does_not_overwrite(tmp_path, monkeypatch):
    monkeypatch.setattr(filestorage_module.settings, "FILE_STORAGE_PATH", str(tmp_path))
    service = FileStorageService()

    first = service.save_file(b"first", "recording.wav")
    second = service.save_file(b"second", "recording.wav")

    assert first != second
    assert open(first, "rb").read() == b"first"


# ── 6-digit codes ────────────────────────────────────────────────────────────

def test_join_code_guessing_is_blocked(client):
    for _ in range(10):
        assert client.post("/api/v1/auth/join", json={"code": "000000"}).status_code == 400

    assert client.post("/api/v1/auth/join", json={"code": "000000"}).status_code == 429


def test_link_code_guessing_is_blocked(client):
    caretaker_headers, _ = register_and_login(client, role="caretaker")
    for _ in range(10):
        response = client.post("/api/v1/care/link", json={"code": "000000"}, headers=caretaker_headers)
        assert response.status_code == 400

    response = client.post("/api/v1/care/link", json={"code": "000000"}, headers=caretaker_headers)
    assert response.status_code == 429


def test_right_code_still_works_after_a_few_mistakes(client):
    caretaker_headers, _ = register_and_login(client, role="caretaker")
    created = client.post("/api/v1/care/patients/create", json=patient_payload("Grandma"), headers=caretaker_headers)
    for _ in range(3):
        client.post("/api/v1/auth/join", json={"code": "000000"})

    joined = client.post("/api/v1/auth/join", json={"code": created.json()["join_code"]["code"]})

    assert joined.status_code == 200


# ── Message audio ────────────────────────────────────────────────────────────

def add_text_message(db_session, conversation_id):
    message = Message(conversation_id=conversation_id, author_type=AuthorType.USER, content="hello")
    db_session.add(message)
    db_session.commit()
    return message.id


def test_cannot_get_audio_of_someone_elses_message(client, db_session):
    _, owner_conversation = register_and_login(client)
    other_headers, _ = register_and_login(client)
    message_id = add_text_message(db_session, owner_conversation)

    assert client.get(f"/api/v1/messages/{message_id}/audio", headers=other_headers).status_code == 403


def test_missing_audio_is_404_not_403(client, db_session):
    headers, conversation_id = register_and_login(client)
    message_id = add_text_message(db_session, conversation_id)

    assert client.get(f"/api/v1/messages/{message_id}/audio", headers=headers).status_code == 404
    assert client.get("/api/v1/messages/999999/audio", headers=headers).status_code == 404
