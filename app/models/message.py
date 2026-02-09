from sqlalchemy import Column, Integer, Text, ForeignKey, DateTime, Enum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from app.db.base_class import Base


class AuthorType(enum.Enum):
    USER = "user"
    AGENT = "agent"


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    author_type = Column(Enum(AuthorType), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    content = Column(Text, nullable=False)
    labels = Column(Text)  # Comma-separated labels

    conversation = relationship("Conversation", back_populates="messages")
