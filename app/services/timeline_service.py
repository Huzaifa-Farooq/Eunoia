from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.message import AuthorType, Message, MessageType
from app.schemas.timeline import TimelineMemoryResponse, UpcomingEventResponse

from datetime import date, datetime, time


class TimelineService:
    def __init__(self, db: Session):
        self.db = db

    def list_memories(
        self,
        user_id: int,
        conversation_id: int,
        limit: int = 20,
        offset: int = 0,
        added_by_user_id: int | None = None,
    ) -> list[TimelineMemoryResponse]:
        """With `added_by_user_id` (a caretaker), only the memories that person added."""
        query = (
            self.db.query(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .filter(
                Conversation.user_id == user_id,
                Message.conversation_id == conversation_id,
                Message.author_type == AuthorType.USER,
                (Message.intent == "memorize") | (Message.intent.is_(None)),
            )
            .order_by(Message.id.desc())
        )
        if added_by_user_id is not None:
            query = query.filter(Message.added_by_user_id == added_by_user_id)

        rows = query.offset(offset).limit(limit).all()
        return [self._to_timeline_memory(row) for row in rows]

    def get_memory_detail(
        self,
        user_id: int,
        conversation_id: int,
        message_id: int,
    ) -> TimelineMemoryResponse | None:
        row = (
            self.db.query(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .filter(
                Conversation.user_id == user_id,
                Message.conversation_id == conversation_id,
                Message.id == message_id,
                Message.author_type == AuthorType.USER,
            )
            .first()
        )

        if not row:
            return None

        return self._to_timeline_memory(row)

    def _to_timeline_memory(self, message: Message) -> TimelineMemoryResponse:
        tags = self._parse_tags(message.labels)
        return TimelineMemoryResponse(
            id=message.id,
            conversation_id=message.conversation_id,
            content=message.content,
            created_at=message.created_at,
            is_audio=(
                message.message_type == MessageType.AUDIO and message.audio_file_id is not None
            ),
            tags=tags,
            added_by_user_id=message.added_by_user_id,
            status=message.status or "not_started",
        )

    def _parse_tags(self, raw_labels: str | None) -> list[str]:
        if not raw_labels:
            return ["Other"]

        parsed: list[str] = []
        for raw in raw_labels.split(","):
            clean = raw.strip()
            if not clean:
                continue
            if clean not in parsed:
                parsed.append(clean)

        if not parsed:
            return ["Other"]

        return parsed

    def list_upcoming(
        self,
        user_id: int,
        conversation_id: int,
        date_from: date,
        date_to: date,
        limit: int = 200,
    ) -> list[UpcomingEventResponse]:
        start = datetime.combine(date_from, time.min)
        end = datetime.combine(date_to, time.max)
        rows = (
            self.db.query(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .filter(
                Conversation.user_id == user_id,
                Message.conversation_id == conversation_id,
                Message.author_type == AuthorType.USER,
                Message.intent == "memorize",
                Message.action_date_source == "extracted",   # real event dates only
                Message.action_date_start >= start,
                Message.action_date_start <= end,
            )
            .order_by(Message.action_date_start.asc(), Message.id.asc())
            .limit(limit)
            .all()
        )
        return [self._to_upcoming(row) for row in rows]

    def _to_upcoming(self, message: Message) -> UpcomingEventResponse:
        end = message.action_date_end
        return UpcomingEventResponse(
            id=message.id,
            conversation_id=message.conversation_id,
            content=message.content,
            event_start=message.action_date_start,
            event_end=end,
            is_range=bool(end and end.date() != message.action_date_start.date()),
            is_audio=(
                message.message_type == MessageType.AUDIO and message.audio_file_id is not None
            ),
            status=message.status or "not_started",
        )
