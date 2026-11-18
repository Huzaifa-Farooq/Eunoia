from sqlalchemy import Column, Integer, ForeignKey
from sqlalchemy.orm import relationship

from app.db.base_class import Base


class MessageReference(Base):
    __tablename__ = "message_references"

    message_id = Column(
        Integer,
        ForeignKey("messages.id", ondelete="CASCADE"),
        primary_key=True,
    )
    referenced_message_id = Column(
        Integer,
        ForeignKey("messages.id", ondelete="CASCADE"),
        primary_key=True,
    )

    message = relationship(
        "Message",
        back_populates="referenced_message_links",
        foreign_keys=[message_id],
    )
    referenced_message = relationship("Message", foreign_keys=[referenced_message_id])
