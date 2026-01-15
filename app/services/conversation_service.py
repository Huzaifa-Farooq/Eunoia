from sqlalchemy.orm import Session
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository
from app.models.message import Message
# from app.ai.agent import Agent  # your LLM wrapper


class ConversationService:
    def __init__(self, db: Session):
        self.convo_repo = ConversationRepository(db)
        self.msg_repo = MessageRepository(db)
        # self.agent = Agent()

    def list_conversations(self, user_id: int):
        return self.convo_repo.list_by_user(user_id=user_id)
    
    def start_conversation(self, user_id: int):
        return self.convo_repo.create(user_id=user_id)
