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

    def get_audio_path(self, message_id: int, user_id: int) -> str:
        message = self.msg_repo.get_by_id(message_id)
        if not message:
            raise HTTPException(status_code=404, detail="Message not found")

        if not self.convo_repo.get_or_create_by_user_id(user_id) or not self.convo_repo.get(message.conversation_id):
            raise HTTPException(status_code=403, detail="Access to this message is forbidden")

        if not self.convo_repo.get(message.conversation_id) or self.convo_repo.get(message.conversation_id).user_id != user_id:
            raise HTTPException(status_code=403, detail="Access to this message is forbidden")

        if not message.audio_file or not message.audio_file.public_url:
            raise HTTPException(status_code=404, detail="Audio not found for this message")

        return message.audio_file.public_url
    
    def delete_message(self, message_id: int, conversation_id: int) -> bool:
        msg = self.msg_repo.get_by_id_and_conversation(message_id, conversation_id)
        if not msg:
            return False

        if msg.author_type != AuthorType.USER:
            raise HTTPException(status_code=403, detail="Only user messages can be deleted")

        try:
            messages_to_delete = [msg]
            if msg.author_type == AuthorType.USER:
                linked_reply = self.msg_repo.get_agent_reply_to_message(conversation_id, msg.id)
                if linked_reply:
                    messages_to_delete.append(linked_reply)

            # Child replies first, then roots, to avoid self-FK ordering issues.
            messages_to_delete.sort(key=lambda m: 0 if m.in_reply_to_message_id is not None else 1)

            audio_to_delete = [m.audio_file for m in messages_to_delete if m.audio_file_id and m.audio_file]

            for message in messages_to_delete:
                self.memory_service.delete_memory(message.id)

            for message in messages_to_delete:
                deleted = self.msg_repo.delete_message(message.id, message.conversation_id)
                if not deleted:
                    raise HTTPException(status_code=500, detail=f"Failed to delete message {message.id}")

            for audio in audio_to_delete:
                audio_deleted = self.audio_file_service.delete_audio_file_with_storage(audio)
                if not audio_deleted:
                    raise HTTPException(status_code=500, detail=f"Failed to delete associated audio {audio.id}")

            self.memory_service.delete_memory(message_id)

            return True
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Failed to hard delete message: {exc}")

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
        print(f"Parsing message: {user_text}")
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
        print(f"Saved user message with ID {user_msg.id} and labels {labels}")

        print(f"Adding memory for message ID {user_msg.id}")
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
        print(f"Getting agent response for conversation {conversation_id} and user {user_id} with labels {labels}")
        agent_reply = self.agent.respond(conversation_id, user_id, labels)

        # Save agent response
        print(f"Saving agent response for message ID {user_msg.id}")
        msg = self.msg_repo.add_message(
            conversation_id=conversation_id,
            role=AuthorType.AGENT,
            content=agent_reply,
            audio_file_id=None,
            message_type=MessageType.TEXT,
            labels=[],
            in_reply_to_message_id=user_msg.id,
        )

        return msg
