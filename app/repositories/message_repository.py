from sqlalchemy.orm import Session
from datetime import datetime, date, time
from app.models.message import Message, AuthorType
from app.models.message_reference import MessageReference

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
            intent: str | None,
            labels: list,
            action_date_start: datetime | None = None,
            action_date_end: datetime | None = None,
            action_date_source: str | None = None,
            referenced_user_message_ids: list[int] | None = None,
            in_reply_to_message_id: int | None = None,
            added_by_user_id: int | None = None,
        ) -> Message:
        msg = Message(
            conversation_id=conversation_id,
            author_type=role,
            content=content,
            labels=",".join(labels) if labels else '',
            message_type=message_type,
            intent=intent,
            action_date_start=action_date_start,
            action_date_end=action_date_end,
            action_date_source=action_date_source,
            audio_file_id=audio_file_id,
            in_reply_to_message_id=in_reply_to_message_id,
            added_by_user_id=added_by_user_id,
        )
        self.db.add(msg)
        self.db.flush()

        if referenced_user_message_ids:
            unique_ids = list(dict.fromkeys(referenced_user_message_ids))
            for referenced_message_id in unique_ids:
                self.db.add(
                    MessageReference(
                        message_id=msg.id,
                        referenced_message_id=referenced_message_id,
                    )
                )

        self.db.refresh(msg)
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

    def get_by_id(self, message_id: int) -> Message | None:
        return self.db.query(Message).filter_by(id=message_id).first()

    def get_agent_reply_to_message(self, conversation_id: int, parent_message_id: int) -> Message | None:
        return (
            self.db.query(Message)
            .filter_by(
                conversation_id=conversation_id,
                author_type=AuthorType.AGENT,
                in_reply_to_message_id=parent_message_id,
            )
            .first()
        )

    def get_latest_user_message(self, conversation_id: int) -> Message | None:
        return (
            self.db.query(Message)
            .filter_by(conversation_id=conversation_id, author_type=AuthorType.USER)
            .order_by(Message.created_at.desc())
            .first()
        )

    def list_by_conversation(self, conversation_id: int, limit: int = 10, offset: int = 0) -> list[Message]:
        return (
            self.db.query(Message)
            .filter_by(conversation_id=conversation_id)
            .order_by(Message.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    def list_all_by_conversation(self, conversation_id: int) -> list[Message]:
        return (
            self.db.query(Message)
            .filter_by(conversation_id=conversation_id)
            .order_by(Message.created_at.desc())
            .all()
        )

    def get_user_messages_by_ids(
            self,
            conversation_id: int,
            message_ids: list[int],
        ) -> list[Message]:
        if not message_ids:
            return []

        return (
            self.db.query(Message)
            .filter(
                Message.conversation_id == conversation_id,
                Message.author_type == AuthorType.USER,
                Message.id.in_(message_ids),
            )
            .order_by(Message.created_at.desc())
            .all()
        )

    def list_user_messages(
            self,
            conversation_id: int,
            date_from: str | None = None,
            date_to: str | None = None,
            exclude_message_ids: list[int] | None = None,
            limit: int = 25,
        ) -> list[Message]:
        query = self.db.query(Message).filter(
            Message.conversation_id == conversation_id,
            Message.author_type == AuthorType.USER,
        )

        if exclude_message_ids:
            query = query.filter(~Message.id.in_(exclude_message_ids))

        if date_from:
            from_dt = datetime.combine(date.fromisoformat(date_from), time.min)
            query = query.filter(Message.created_at >= from_dt)

        if date_to:
            to_dt = datetime.combine(date.fromisoformat(date_to), time.max)
            query = query.filter(Message.created_at <= to_dt)

        return query.order_by(Message.created_at.desc()).limit(limit).all()
