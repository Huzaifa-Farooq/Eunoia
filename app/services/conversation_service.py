from sqlalchemy.orm import Session
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository
from app.models.conversation import Conversation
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
    
    def user_has_access_to_conversation(self, user_id: int, conversation_id: int) -> bool:
        convo = self.convo_repo.get(conversation_id)
        return convo is not None and convo.user_id == user_id

    def delete_by_id(self, conversation_id: int):
        self.convo_repo.delete(conversation_id)

    def get_by_id(self, conversation_id: int) -> Conversation:
        return self.convo_repo.get(conversation_id)
