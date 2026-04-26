from sqlalchemy.orm import Session
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository
from app.services.audio_file_service import AudioFileService
from app.services.memory_service import MemoryService
from app.models.conversation import Conversation
# from app.ai.agent import Agent  # your LLM wrapper


class ConversationService:
    def __init__(self, db: Session):
        self.convo_repo = ConversationRepository(db)
        self.msg_repo = MessageRepository(db)
        self.audio_file_service = AudioFileService(db)
        self.memory_service = MemoryService(db)
        # self.agent = Agent()

    def list_conversations(self, user_id: int):
        return self.convo_repo.list_by_user(user_id=user_id)
    
    def start_conversation(self, user_id: int):
        return self.convo_repo.get_or_create_by_user_id(user_id=user_id)
    
    def user_has_access_to_conversation(self, user_id: int, conversation_id: int) -> bool:
        convo = self.convo_repo.get(conversation_id)
        return convo is not None and convo.user_id == user_id

    def delete_by_id(self, conversation_id: int):
        messages = self.msg_repo.list_all_by_conversation(conversation_id)
        for msg in messages:
            if msg.audio_file_id and msg.audio_file:
                self.audio_file_service.delete_audio_file_with_storage(msg.audio_file)
            self.memory_service.delete_memory(msg.id)

        self.convo_repo.delete(conversation_id)

    def get_by_id(self, conversation_id: int) -> Conversation:
        return self.convo_repo.get(conversation_id)
