from sqlalchemy.orm import Session
from app.models.message import Message

class MessageRepository:
    def __init__(self, db: Session):
        self.db = db

    def add_message(
            self, 
            conversation_id: int, 
            role: str, 
            content: str, 
            audio_file_id: int | None,
            message_type: str,
            labels: list
        ) -> Message:
        msg = Message(
            conversation_id=conversation_id,
            author_type=role,
            content=content,
            labels=",".join(labels) if labels else '',
            message_type=message_type,
            audio_file_id=audio_file_id
        )
        self.db.add(msg)
        self.db.commit()
        self.db.refresh(msg)
        return msg
    
    def delete_message(self, message_id: int, conversation_id: int) -> None:
        msg = (
            self.db.query(Message)
            .filter_by(id=message_id, conversation_id=conversation_id)
            .first()
        )
        if msg:
            self.db.delete(msg)
            self.db.commit()
            return True
        
        return False
    
    def get_by_id_and_conversation(self, message_id: int, conversation_id: int) -> Message | None:
        return (
            self.db.query(Message)
            .filter_by(id=message_id, conversation_id=conversation_id)
            .first()
        )

    def list_by_conversation(self, conversation_id: int, limit: int = 10, offset: int = 0) -> list[Message]:
        return (
            self.db.query(Message)
            .filter_by(conversation_id=conversation_id)
            .order_by(Message.created_at)
            .offset(offset)
            .limit(limit)
            .all()
        )
