from sqlalchemy.orm import Session
from app.models.conversation import Conversation


class ConversationRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, user_id: int, agent_id: int = 1) -> Conversation:
        convo = Conversation(user_id=user_id, agent_id=agent_id)
        self.db.add(convo)
        self.db.commit()
        self.db.refresh(convo)
        return convo

    def get(self, conversation_id: int) -> Conversation | None:
        return self.db.query(Conversation).filter_by(id=conversation_id).first()

    def list_by_user(self, user_id: int, limit: int = 10, offset: int = 0) -> list[Conversation]:
        return (
            self.db.query(Conversation)
            .filter_by(user_id=user_id)
            .order_by(Conversation.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
    
    def delete(self, conversation_id: int) -> None:
        convo = self.get(conversation_id)
        if convo:
            self.db.delete(convo)
            self.db.commit()
