import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


# Ensure required settings are available for app startup in tests.
os.environ.setdefault("DB_URL", "sqlite://")
os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("ALGORITHM", "HS256")
os.environ.setdefault("PINECONE_API_KEY", "test-pinecone-key")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
os.environ.setdefault("REFRESH_TOKEN_EXPIRE_DAYS", "7")
os.environ.setdefault("FILE_STORAGE_PATH", "./tmp_test_storage")
# Most tests sign in directly; tests/test_email_codes.py switches verification on.
os.environ.setdefault("EMAIL_VERIFICATION_ENABLED", "false")
os.environ.setdefault("SMTP_HOST", "")

from app.main import app
from app.core.rate_limit import code_attempt_limiter
from app.db.base_class import Base
from app.db.session import get_db
from app.models.agent import Agent
from app.models.audio_file import AudioFile
import app.services.message_service as message_service_module


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()

    # Conversation creation defaults to agent_id=1.
    default_agent = Agent(id=1, name="Test Agent", system_prompt="You are a test agent")
    session.add(default_agent)
    session.commit()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session, monkeypatch):
    class DummyMemoryService:
        def __init__(self, db):
            self.db = db

        def add_memory(self, memory_id: int, memory: str, metadata: dict | None = None):
            return None

        def delete_memory(self, memory_id: int):
            return None
        
        def recall(self, user_id: int, conversation_id: int, query_text: str,
                   labels=None, min_similarity=0.5, date_from=None, date_to=None,
                   exclude_message_ids=None, exclude_conversation_ids=None, top_k=20):
            return {
                "answer": "Mocked recall result",
                "referenced_user_message_ids": [],
                "retrieval_diagnostics": {
                    "date_filter_used": "none",
                    "retrieval_stage": "strict",
                }
            }
        
        def summarize(self, user_id: int, conversation_id: int, query_text: str,
                      labels=None, min_similarity=0.5, date_from=None, date_to=None,
                      exclude_message_ids=None, exclude_conversation_ids=None, top_k=50):
            return {
                "answer": "Mocked summary result",
                "referenced_user_message_ids": [],
                "retrieval_diagnostics": {
                    "date_filter_used": "none",
                    "retrieval_stage": "strict",
                }
            }

    class DummyAudioFileService:
        def __init__(self, db):
            self.db = db

        def save_audio_file(self, audio_file):
            audio = AudioFile(duration=1, public_url="dummy.wav")
            self.db.add(audio)
            self.db.commit()
            self.db.refresh(audio)
            return audio

        def transcribe_audio_file(self, audio_file: AudioFile) -> str:
            return "transcribed audio text"

        def delete_audio_file_with_storage(self, audio_file: AudioFile) -> bool:
            self.db.delete(audio_file)
            self.db.commit()
            return True

    monkeypatch.setattr(message_service_module, "MemoryService", DummyMemoryService)
    monkeypatch.setattr(message_service_module, "AudioFileService", DummyAudioFileService)

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    code_attempt_limiter.reset()  # wrong-code counts must not leak between tests

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture()
def unique_email() -> str:
    return f"user_{uuid.uuid4().hex[:10]}@example.com"


@pytest.fixture()
def auth_headers(client, unique_email):
    register_payload = {
        "name": "Test User",
        "email": unique_email,
        "password": "strong-password-123",
    }
    register_response = client.post("/api/v1/auth/register", json=register_payload)
    assert register_response.status_code == 200

    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": unique_email, "password": register_payload["password"]},
    )
    assert login_response.status_code == 200

    access_token = login_response.json()["access_token"]
    return {"Authorization": f"Bearer {access_token}"}
