def test_register_creates_one_conversation(client, unique_email):
    register_payload = {
        "name": "Conversation User",
        "email": unique_email,
        "password": "my-password-123",
    }
    register_response = client.post("/api/v1/auth/register", json=register_payload)
    assert register_response.status_code == 200

    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": unique_email, "password": register_payload["password"]},
    )
    assert login_response.status_code == 200
    headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}

    first_create = client.post("/api/v1/conversations/create", headers=headers)
    second_create = client.post("/api/v1/conversations/create", headers=headers)

    assert first_create.status_code == 200
    assert second_create.status_code == 200
    assert first_create.json()["id"] == second_create.json()["id"]

    conversation_id = first_create.json()["id"]
    conversation_detail = client.get(
        f"/api/v1/conversations/{conversation_id}",
        headers=headers,
    )
    assert conversation_detail.status_code == 200
    assert conversation_detail.json()["id"] == conversation_id

def create_conversation(client, auth_headers):
    response = client.post("/api/v1/conversations/create", headers=auth_headers)
    assert response.status_code == 200
    return response.json()["id"]


def test_register(client, unique_email):
    payload = {
        "name": "Register User",
        "email": unique_email,
        "password": "my-password-123",
    }

    response = client.post("/api/v1/auth/register", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == payload["email"]
    assert data["name"] == payload["name"]
    assert "id" in data


def test_login(client, unique_email):
    register_payload = {
        "name": "Login User",
        "email": unique_email,
        "password": "my-password-123",
    }
    client.post("/api/v1/auth/register", json=register_payload)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": unique_email, "password": register_payload["password"]},
    )

    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


def test_send_message(client, auth_headers):
    conversation_id = create_conversation(client, auth_headers)

    response = client.post(
        "/api/v1/messages/create",
        data={"conversation_id": str(conversation_id), "operation": "memorize", "content": "hello from text"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["conversation_id"] == conversation_id
    assert data["author_type"] == "agent"
    assert data["content"] == "I've noted that down. Status: Not started."
    assert [m["status"] for m in data["referenced_memories"]] == ["not_started"]


def test_send_audio_message(client, auth_headers):
    conversation_id = create_conversation(client, auth_headers)

    response = client.post(
        "/api/v1/messages/create",
        data={"conversation_id": str(conversation_id), "operation": "memorize"},
        files={"audio": ("clip.wav", b"fake audio bytes", "audio/wav")},
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["conversation_id"] == conversation_id
    assert data["author_type"] == "agent"


def test_delete_message(client, auth_headers):
    conversation_id = create_conversation(client, auth_headers)

    send_response = client.post(
        "/api/v1/messages/create",
        data={"conversation_id": str(conversation_id), "operation": "memorize", "content": "message to delete"},
        headers=auth_headers,
    )
    assert send_response.status_code == 200

    list_response = client.get(
        f"/api/v1/messages/?conversation_id={conversation_id}",
        headers=auth_headers,
    )
    assert list_response.status_code == 200
    messages = list_response.json()

    user_message = next(msg for msg in messages if msg["author_type"] == "user")

    delete_response = client.post(
        f"/api/v1/messages/delete?conversation_id={conversation_id}",
        json={"message_id": user_message["id"], "conversation_id": conversation_id},
        headers=auth_headers,
    )

    assert delete_response.status_code == 200
    assert delete_response.json()["success"] is True

    after_delete_response = client.get(
        f"/api/v1/messages/?conversation_id={conversation_id}",
        headers=auth_headers,
    )
    assert after_delete_response.status_code == 200
    after_messages = after_delete_response.json()
    assert all(msg["id"] != user_message["id"] for msg in after_messages)


from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def _upcoming(client, headers, cid, days=3):
    today = datetime.now(ZoneInfo("Asia/Karachi")).date()
    end = today + timedelta(days=days)
    return client.get(
        f"/api/v1/timeline/upcoming?conversation_id={cid}&date_from={today}&date_to={end}",
        headers=headers,
    )


def test_upcoming_lists_dated_memory_only(client, auth_headers):
    cid = client.post("/api/v1/conversations/create", headers=auth_headers).json()["id"]
    for text in ["Tomorrow I have a dentist appointment with Dr. Hamid.",
                 "I bought a new laptop for 240000 rupees."]:
        r = client.post("/api/v1/messages/create", headers=auth_headers,
                        data={"conversation_id": str(cid), "operation": "memorize", "content": text})
        assert r.status_code == 200

    r = _upcoming(client, auth_headers, cid)
    assert r.status_code == 200
    contents = [e["content"] for e in r.json()]
    assert any("dentist" in c for c in contents)
    assert not any("laptop" in c for c in contents)

