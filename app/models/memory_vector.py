from sqlalchemy import Column, ForeignKey, Integer
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector

from app.db.base_class import Base


class MessageEmbedding(Base):
    __tablename__ = "message_embeddings"

    message_id = Column(Integer, ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    embedding = Column(Vector(384), nullable=False)

    message = relationship("Message", back_populates="embedding", uselist=False)
