from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import Settings

from app.models.user import User
from app.models.agent import Agent
from app.models.conversation import Conversation
from app.models.audio_file import AudioFile
from app.models.message import Message
from app.models.memory_vector import MessageEmbedding
from app.models.care_link import CareLink
from app.models.link_code import LinkCode
from app.models.care_reminder import CareReminder
from app.models.reminder_log import ReminderLog
from app.models.care_alert import CareAlert
from app.models.email_code import EmailCode


settings = Settings()

# pre-ping: reconnect quietly if Postgres was restarted (e.g. Docker went idle)
engine = create_engine(settings.DATABASE_URL, future=True, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
