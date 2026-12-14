from sqlalchemy.orm import Session
from fastapi import HTTPException, UploadFile
from datetime import date, datetime, time

from app.core.logging import get_logger

from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository
from app.repositories.care_reminder_repository import CareReminderRepository

from app.services.audio_file_service import AudioFileService
from app.services.memory_service import MemoryService

from app.models.message import Message, AuthorType, MessageType

from app.pipelines.query_parser.query_parser import parse_query
from app.pipelines.query_parser.reminder_parser import describe_schedule
from app.schemas.status import status_label


logger = get_logger(__name__)


class MessageService:
    def __init__(self, db: Session):
        self.convo_repo = ConversationRepository(db)
        self.msg_repo = MessageRepository(db)
        self.reminder_repo = CareReminderRepository(db)
        self.audio_file_service = AudioFileService(db)
        self.memory_service = MemoryService(db)

    def _save_user_message(
            self,
            conversation_id: int,
            user_text: str,
            audio_file_id: int | None,
            audio_file: UploadFile | None,
            operation: str,
            labels: list[str],
            action_date_start: datetime | None = None,
            action_date_end: datetime | None = None,
            action_date_source: str | None = None,
            added_by_user_id: int | None = None,
        ) -> Message:
        return self.msg_repo.add_message(
            conversation_id=conversation_id,
            role=AuthorType.USER,
            content=user_text,
            audio_file_id=audio_file_id,
            message_type=MessageType.AUDIO if audio_file else MessageType.TEXT,
            intent=operation,
            labels=labels,
            action_date_start=action_date_start,
            action_date_end=action_date_end,
            action_date_source=action_date_source,
            added_by_user_id=added_by_user_id,
        )
    
    def _save_agent_message(
            self,
            conversation_id: int,
            user_message_id: int,
            content: str,
            referenced_user_message_ids: list[int] | None = None,
        ) -> Message:
        return self.msg_repo.add_message(
            conversation_id=conversation_id,
            role=AuthorType.AGENT,
            content=content,
            audio_file_id=None,
            message_type=MessageType.TEXT,
            intent=None,
            labels=[],
            in_reply_to_message_id=user_message_id,
            referenced_user_message_ids=referenced_user_message_ids,
        )

    @staticmethod
    def _memorize_reply(user_msg: Message) -> str:
        """e.g. "I've noted that down. Status: Not started." plus a nudge for past events."""
        reply = f"I've noted that down. Status: {status_label(user_msg.status)}."
        if user_msg.is_past_event:
            reply += " This event's date has already passed, so update its status if it's done."
        return reply

    def _create_reminder_from_message(
            self,
            conversation_id: int,
            schedule: dict,
            created_by_id: int,
            source_message_id: int,
        ) -> str | None:
        """Creates the reminder a memorized message describes (it had a day and a time).
        Returns a line for the reply, e.g. "I've also set a reminder: Call mom, every Sunday at 5:00 PM."""
        conversation = self.convo_repo.get(conversation_id)
        if not conversation:
            return None
        try:
            reminder = self.reminder_repo.create(
                patient_id=conversation.user_id,
                created_by_id=created_by_id,
                title=schedule["title"],
                details=None,
                time_of_day=schedule["time_of_day"],
                repeat_days=schedule["repeat_days"],
                requires_confirmation=True,
                alert_if_missed=True,
                alert_after_minutes=30,
                scheduled_date=schedule["scheduled_date"],
                source_message_id=source_message_id,
            )
        except Exception as exc:  # the memory is saved either way
            logger.warning("Could not create reminder from message conversation_id={} error={}", conversation_id, exc)
            return None
        logger.info("Reminder created from message reminder_id={} patient_id={}", reminder.id, reminder.patient_id)
        return f"I've also set a reminder: {reminder.title}, {describe_schedule(schedule)}."

    def _normalize_operation(self, operation: str) -> str:
        normalized = (operation or "").strip().lower()
        if normalized not in {"memorize", "recall", "summarize"}:
            raise HTTPException(
                status_code=400,
                detail="operation must be one of: memorize, recall, summarize",
            )
        return normalized

    def _resolve_action_dates(
            self,
            parsed_date: dict,
        ) -> tuple[datetime, datetime, str]:
        if not parsed_date.get("matched"):
            return None, None, None   # event date unknown: store NULL, not "now"

        date_from = parsed_date.get("date_from")
        date_to = parsed_date.get("date_to")
        from_value = date.fromisoformat(date_from) if date_from else datetime.utcnow().date()
        to_value = date.fromisoformat(date_to) if date_to else from_value
        return (
            datetime.combine(from_value, time.min),
            datetime.combine(to_value, time.max),
            "extracted",
        )

    def _build_summary_text(self, user_messages: list[Message], date_label: str | None = None) -> str:
        if not user_messages:
            return "I could not find enough user messages to summarize for that request."

        header = "Here is a summary of what you shared"
        if date_label:
            header += f" ({date_label})"
        header += ":"

        preview = [f"- {m.content}" for m in user_messages[:5]]
        return header + "\n" + "\n".join(preview)

    def get_messages(self, conversation_id: int, limit: int = 10, offset: int = 0) -> list[Message]:
        return self.msg_repo.list_by_conversation(conversation_id, limit, offset)

    def get_audio_path(self, message_id: int, user_id: int) -> str:
        message = self.msg_repo.get_by_id(message_id)
        if not message:
            raise HTTPException(status_code=404, detail="Message not found")

        conversation = self.convo_repo.get(message.conversation_id)
        if not conversation or conversation.user_id != user_id:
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
            operation: str,
            user_text: str | None = None,
            audio_file: UploadFile | None = None,
            added_by_user_id: int | None = None,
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

        print("sdfdsfsdfsd3")

        audio_file_id = aud_obj.id if aud_obj else None
        operation = self._normalize_operation(operation)
        parsed = parse_query(user_text)
        parsed_date = parsed.get("date") or {}
        date_from = parsed_date.get("date_from") if parsed_date.get("matched") else None
        date_to = parsed_date.get("date_to") if parsed_date.get("matched") else None
        labels = parsed.get("labels") or []

        print("sdfdsfsdfsd4")

        action_date_start: datetime | None = None
        action_date_end: datetime | None = None
        action_date_source: str | None = None
        if operation == "memorize":
            action_date_start, action_date_end, action_date_source = self._resolve_action_dates(parsed_date)

        print("sdfdsfsdfsd5")

        logger.info(
            "Parsed user query operation='{}' parser_intent='{}' labels={} date_from={} date_to={} action_date_source={}",
            operation,
            parsed.get("intent"),
            labels,
            date_from,
            date_to,
            action_date_source,
        )

        user_msg = self._save_user_message(
            conversation_id=conversation_id,
            user_text=user_text,
            audio_file_id=audio_file_id,
            audio_file=audio_file,
            operation=operation,
            labels=labels,
            action_date_start=action_date_start,
            action_date_end=action_date_end,
            action_date_source=action_date_source,
            added_by_user_id=added_by_user_id,
        )

        if operation == "memorize":
            self.memory_service.add_memory(
                memory_id=user_msg.id,
                memory=user_text,
            )
            reply = self._memorize_reply(user_msg)
            # "every sunday at 5PM", "12 September 2PM": a day and a time also make a reminder
            schedule = parsed.get("reminder")
            if schedule:
                reminder_line = self._create_reminder_from_message(
                    conversation_id, schedule, created_by_id=added_by_user_id or user_id, source_message_id=user_msg.id
                )
                if reminder_line:
                    reply += " " + reminder_line
            return self._save_agent_message(
                conversation_id=conversation_id,
                user_message_id=user_msg.id,
                content=reply,
                referenced_user_message_ids=[user_msg.id],
            )

        if operation == "summarize":
            summary_result = self.memory_service.summarize(
                user_id=user_id,
                conversation_id=conversation_id,
                query_text=user_text,
                labels=labels,
                date_from=date_from,
                date_to=date_to,
                exclude_message_ids=[user_msg.id],
            )
            return self._save_agent_message(
                conversation_id=conversation_id,
                user_message_id=user_msg.id,
                content=summary_result["answer"],
                referenced_user_message_ids=summary_result["referenced_user_message_ids"],
            )

        recall_result = self.memory_service.recall(
            user_id=user_id,
            conversation_id=conversation_id,
            query_text=user_text,
            labels=labels,
            date_from=date_from,
            date_to=date_to,
            exclude_message_ids=[user_msg.id],
        )
        return self._save_agent_message(
            conversation_id=conversation_id,
            user_message_id=user_msg.id,
            content=recall_result["answer"],
            referenced_user_message_ids=recall_result["referenced_user_message_ids"],
        )
