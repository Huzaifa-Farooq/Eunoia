from sqlalchemy import Column, Integer, Text, ForeignKey, DateTime, Enum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from app.db.base_class import Base


class AuthorType(enum.Enum):
    USER = "user"
    AGENT = "agent"


class MessageType(enum.Enum):
    TEXT = "text"
    AUDIO = "audio"


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    author_type = Column(Enum(AuthorType), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    content = Column(Text, nullable=False)
    message_type = Column(Enum(MessageType), nullable=False, default=MessageType.TEXT)
    intent = Column(Text, nullable=True)
    labels = Column(Text)
    action_date_start = Column(DateTime, nullable=True)
    action_date_end = Column(DateTime, nullable=True)
    action_date_source = Column(Text, nullable=True)

    audio_file_id = Column(Integer, ForeignKey("audio_files.id"), nullable=True)
    in_reply_to_message_id = Column(Integer, ForeignKey("messages.id"), nullable=True)
    # set when a caretaker saved this memory on the patient's behalf
    added_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    conversation = relationship("Conversation", back_populates="messages")
    audio_file = relationship("AudioFile", cascade="all, delete")
    in_reply_to_message = relationship("Message", remote_side=[id], foreign_keys=[in_reply_to_message_id])
    referenced_message_links = relationship(
        "MessageReference",
        back_populates="message",
        cascade="all, delete-orphan",
        passive_deletes=True,
        foreign_keys="MessageReference.message_id",
    )
    embedding = relationship(
        "MessageEmbedding",
        back_populates="message",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def referenced_user_message_ids(self) -> list[int]:
        return [link.referenced_message_id for link in self.referenced_message_links or []]
