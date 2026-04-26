from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import Settings

from app.models.user import User
from app.models.agent import Agent
from app.models.conversation import Conversation
from app.models.audio_file import AudioFile
from app.models.message import Message
from app.models.memory_vector import MessageEmbedding


settings = Settings()

engine = create_engine(settings.DATABASE_URL, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
