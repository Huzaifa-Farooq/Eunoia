from sqlalchemy.orm import Session
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository
from app.services.audio_file_service import AudioFileService
from app.models.message import Message, AuthorType, MessageType
from app.ai.classifier import MessageClassifier
from app.ai.agent import Agent
from app.services.memory_service import MemoryService
from fastapi import HTTPException, UploadFile


class MessageService:
    def __init__(self, db: Session):
        self.convo_repo = ConversationRepository(db)
        self.msg_repo = MessageRepository(db)
        self.audio_file_service = AudioFileService(db)
        self.memory_service = MemoryService()
        self.classifier = MessageClassifier()
        self.agent = Agent()

    def get_messages(self, conversation_id: int, limit: int = 10, offset: int = 0) -> list[Message]:
        return self.msg_repo.list_by_conversation(conversation_id, limit, offset)
    
    def delete_message(self, message_id: int, conversation_id: int) -> bool:
        msg = self.msg_repo.get_by_id_and_conversation(message_id, conversation_id)
        if not msg:
            return False

        if msg.audio_file_id and msg.audio_file:
            self.audio_file_service.delete_audio_file_with_storage(msg.audio_file)

        self.memory_service.delete_memory(msg.id)
        self.msg_repo.delete_message(msg.id, msg.conversation_id)
        return True

    def send_message(
            self, 
            conversation_id: int, 
            user_id: int, 
            user_text: str | None = None,
            audio_file: UploadFile | None = None,
        ) -> Message:
        # if we have audio file then save it in db and get transcription, else transcription is empty string
        transcription = ''
        aud_obj = None
        if audio_file:
            aud_obj = self.audio_file_service.save_audio_file(audio_file)
            transcription = self.audio_file_service.transcribe_audio_file(aud_obj)

        user_text = (user_text or transcription or "").strip()
        if not user_text:
            raise HTTPException(status_code=400, detail="Either text or audio input is required")

        audio_file_id = aud_obj.id if aud_obj else None

        # get labels/categories
        labels = self.classifier.get_category_labels(user_text)

        # Save user message
        user_msg = self.msg_repo.add_message(
            conversation_id=conversation_id, 
            role=AuthorType.USER, 
            content=user_text, 
            audio_file_id=audio_file_id,
            message_type=MessageType.AUDIO if audio_file else MessageType.TEXT,
            labels=labels
        )

        self.memory_service.add_memory(
            memory_id=user_msg.id,
            memory=user_text,
            metadata={
                "user_id": user_id,
                "conversation_id": conversation_id,
                "labels": ",".join(labels),
                "created_at": user_msg.created_at.isoformat(),
            },
        )

        # Ask the agent
        agent_reply = self.agent.respond(conversation_id, user_id, labels)

        # Save agent response
        msg = self.msg_repo.add_message(
            conversation_id=conversation_id,
            role=AuthorType.AGENT,
            content=agent_reply,
            audio_file_id=None,
            message_type=MessageType.TEXT,
            labels=labels,
        )

        return msg
