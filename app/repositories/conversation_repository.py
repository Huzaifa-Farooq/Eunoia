from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.models.conversation import Conversation


class ConversationRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, user_id: int, agent_id: int = 1) -> Conversation:
        print(f"Attempting to create conversation for user_id={user_id} with agent_id={agent_id}")
        existing = self.get_by_user_id(user_id)
        if existing:
            print(f"Conversation already exists for user_id={user_id}, returning existing conversation with id={existing.id}")
            return existing

        print(f"No existing conversation found for user_id={user_id}, creating new one.")
        convo = Conversation(user_id=user_id, agent_id=agent_id)
        self.db.add(convo)
        self.db.commit()
        self.db.refresh(convo)
        return convo

    def get_by_user_id(self, user_id: int) -> Conversation | None:
        return self.db.query(Conversation).filter_by(user_id=user_id).first()

    def get_or_create_by_user_id(self, user_id: int, agent_id: int = 1) -> Conversation:
        return self.create(user_id=user_id, agent_id=agent_id)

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
