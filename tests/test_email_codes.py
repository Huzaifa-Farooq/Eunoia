import uuid

import pytest

from app.core.config import settings
from app.models.email_code import EmailCode
from app.services.email_code_service import EmailCodeService


@pytest.fixture()
def codes(monkeypatch):
    """Turns verification on and captures the codes instead of emailing them."""
    sent = {}
    monkeypatch.setattr(settings, "EMAIL_VERIFICATION_ENABLED", True)
    monkeypatch.setattr(EmailCodeService, "_deliver", lambda self, row, code: sent.__setitem__(row.email, code))
    return sent


def _register(client, codes, role="user", email=None):
    email = email or f"{role}_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/v1/auth/register", json={"name": "Hamza", "email": email, "password": "strong-pass-1", "role": role})
    assert r.status_code == 200
    body = r.json()
    assert body["verification_required"] is True and "access_token" not in body
    return email, body["verification_token"]


def _verify(client, token, code):
    return client.post("/api/v1/auth/verify-code", json={"verification_token": token, "code": code})


def test_signup_needs_the_emailed_code(client, codes):
    email, token = _register(client, codes)
    wrong = "000000" if codes[email] != "000000" else "111111"
    bad = _verify(client, token, wrong)
    assert bad.status_code == 400 and "4 tries left" in bad.json()["detail"]

    ok = _verify(client, token, codes[email])
    assert ok.status_code == 200 and ok.json()["access_token"]
    assert _verify(client, token, codes[email]).status_code == 400  # one use only


def test_login_returns_tokens_without_a_second_code(client, codes):
    email, token = _register(client, codes)
    _verify(client, token, codes[email])
    codes.clear()

    login = client.post("/api/v1/auth/login", json={"email": email, "password": "strong-pass-1"})
    assert login.status_code == 200
    assert "access_token" in login.json() and "verification_required" not in login.json()
    assert codes == {}  # no email code is sent at login
    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert me.json()["email"] == email

    assert client.post("/api/v1/auth/login", json={"email": email, "password": "nope"}).status_code == 401


def test_too_many_wrong_codes_locks_the_code(client, codes):
    email, token = _register(client, codes)
    wrong = "000000" if codes[email] != "000000" else "111111"
    for _ in range(5):
        _verify(client, token, wrong)
    assert _verify(client, token, codes[email]).status_code == 400


def test_resend_waits_then_replaces_the_code(client, codes, db_session):
    email, token = _register(client, codes)
    assert client.post("/api/v1/auth/resend-code", json={"verification_token": token}).status_code == 429

    row = db_session.query(EmailCode).filter_by(token=token).first()
    from datetime import timedelta
    row.sent_at = row.sent_at - timedelta(minutes=1)
    db_session.commit()
    old = codes[email]
    assert client.post("/api/v1/auth/resend-code", json={"verification_token": token}).status_code == 200
    if old != codes[email]:
        assert _verify(client, token, old).status_code == 400
    assert _verify(client, token, codes[email]).status_code == 200


def test_unverified_signup_can_be_claimed_again(client, codes):
    email, _ = _register(client, codes)
    _, token2 = _register(client, codes, email=email)  # same email, never confirmed
    assert _verify(client, token2, codes[email]).status_code == 200


def test_patient_account_is_created_only_after_code(client, codes):
    caretaker_email, token = _register(client, codes, role="caretaker")
    headers = {"Authorization": f"Bearer {_verify(client, token, codes[caretaker_email]).json()['access_token']}"}
    patient_email = f"patient_{uuid.uuid4().hex[:8]}@example.com"

    pending = client.post(
        "/api/v1/care/patients/create",
        json={"name": "Fatima", "email": patient_email, "password": "patient-pass-1", "relationship_type": "Mother"},
        headers=headers,
    ).json()
    assert pending["verification_required"] is True and pending["patient"] is None
    assert client.get("/api/v1/care/patients", headers=headers).json() == []

    done = client.post(
        "/api/v1/care/patients/verify",
        json={"verification_token": pending["verification_token"], "code": codes[patient_email]},
        headers=headers,
    )
    assert done.status_code == 200
    assert done.json()["patient"]["name"] == "Fatima"
    assert len(done.json()["join_code"]["code"]) == 6
    assert [p["name"] for p in client.get("/api/v1/care/patients", headers=headers).json()] == ["Fatima"]

    # the patient can now log in with that email + password
    login = client.post("/api/v1/auth/login", json={"email": patient_email, "password": "patient-pass-1"})
    assert login.status_code == 200 and "access_token" in login.json()


def test_another_caretaker_cannot_use_the_patient_code(client, codes):
    a_email, a_token = _register(client, codes, role="caretaker")
    a = {"Authorization": f"Bearer {_verify(client, a_token, codes[a_email]).json()['access_token']}"}
    b_email, b_token = _register(client, codes, role="caretaker")
    b = {"Authorization": f"Bearer {_verify(client, b_token, codes[b_email]).json()['access_token']}"}
    patient_email = f"patient_{uuid.uuid4().hex[:8]}@example.com"
    pending = client.post(
        "/api/v1/care/patients/create",
        json={"name": "Fatima", "email": patient_email, "password": "patient-pass-1"},
        headers=a,
    ).json()
    r = client.post(
        "/api/v1/care/patients/verify",
        json={"verification_token": pending["verification_token"], "code": codes[patient_email]},
        headers=b,
    )
    assert r.status_code == 403


# ── Forgot password ─────────────────────────────────────────────────────

def _verified_account(client, codes, password="old-pass-1"):
    email = f"user_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/v1/auth/register", json={"name": "Hamza", "email": email, "password": password})
    assert _verify(client, r.json()["verification_token"], codes[email]).status_code == 200
    return email


def _reset(client, token, code, new_password="new-pass-1"):
    return client.post("/api/v1/auth/reset-password",
                       json={"verification_token": token, "code": code, "new_password": new_password})


def test_forgot_password_resets_with_the_emailed_code(client, codes):
    email = _verified_account(client, codes)
    started = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert started.status_code == 200
    token = started.json()["verification_token"]

    wrong = "000000" if codes[email] != "000000" else "111111"
    assert _reset(client, token, wrong).status_code == 400

    ok = _reset(client, token, codes[email])
    assert ok.status_code == 200 and "access_token" in ok.json()  # signed in straight away
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "old-pass-1"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "new-pass-1"}).status_code == 200
    assert _reset(client, token, codes[email], "another-pass").status_code == 400  # one use only


def test_forgot_password_unknown_email(client, codes):
    assert client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"}).status_code == 404


def test_forgot_password_waits_before_another_code(client, codes):
    email = _verified_account(client, codes)
    assert client.post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
    again = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert again.status_code == 429


def test_reset_password_rejects_a_signup_code(client, codes):
    email = f"user_{uuid.uuid4().hex[:8]}@example.com"
    _, signup_token = _register(client, codes, email=email)
    assert _reset(client, signup_token, codes[email]).status_code == 400  # only reset codes can set a password
