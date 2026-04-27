from datetime import date, datetime, time

from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.message import Message
from app.models.memory_vector import MessageEmbedding
from app.schemas.memory import MemoryQueryFilters


class MessageEmbeddingRepository:
    def __init__(self, db: Session):
        self.db = db

    def upsert_memory(
            self,
            message_id: int,
            embedding: list[float],
        ) -> MessageEmbedding:
        memory = self.db.query(MessageEmbedding).filter_by(message_id=message_id).first()
        if not memory:
            memory = MessageEmbedding(message_id=message_id)
            self.db.add(memory)

        memory.embedding = embedding

        self.db.commit()
        self.db.refresh(memory)
        return memory

    def delete_memory(self, message_id: int) -> None:
        memory = self.db.query(MessageEmbedding).filter_by(message_id=message_id).first()
        if memory:
            self.db.delete(memory)
            self.db.commit()

    def _apply_filters(self, query, filters: MemoryQueryFilters | None):
        if not filters:
            return query

        user_id = filters.user_id
        if user_id is not None:
            query = query.filter(Conversation.user_id == user_id)

        conversation_id = filters.conversation_id
        if conversation_id is not None:
            query = query.filter(Message.conversation_id == conversation_id)

        author_type = filters.author_type
        if author_type is not None:
            query = query.filter(Message.author_type == author_type)

        intent = filters.intent
        if intent is not None:
            query = query.filter(Message.intent == intent)

        # TODO: avoid labels. Instead use it in scoring
        # labels = filters.labels
        # if labels:
        #     query = query.filter(Message.labels.ilike(f"%{labels}%"))

        created_date_range = filters.created_date_range
        if created_date_range:
            from_value = created_date_range.date_from
            to_value = created_date_range.date_to
            if from_value:
                if isinstance(from_value, str):
                    from_value = datetime.combine(date.fromisoformat(from_value), time.min)
                query = query.filter(Message.created_at >= from_value)
            if to_value:
                if isinstance(to_value, str):
                    to_value = datetime.combine(date.fromisoformat(to_value), time.max)
                query = query.filter(Message.created_at <= to_value)

        action_date_range = filters.action_date_range
        if action_date_range:
            from_value = action_date_range.date_from
            to_value = action_date_range.date_to

            query = query.filter(Message.action_date_start.isnot(None), Message.action_date_end.isnot(None))

            if from_value:
                if isinstance(from_value, str):
                    from_value = datetime.combine(date.fromisoformat(from_value), time.min)
                query = query.filter(Message.action_date_end >= from_value)

            if to_value:
                if isinstance(to_value, str):
                    to_value = datetime.combine(date.fromisoformat(to_value), time.max)
                query = query.filter(Message.action_date_start <= to_value)

        return query

    def _apply_exclusions(self, query, filters: MemoryQueryFilters | None):
        if not filters:
            return query

        if filters.excluded_message_ids:
            query = query.filter(~Message.id.in_(filters.excluded_message_ids))

        if filters.excluded_conversation_ids:
            query = query.filter(~Message.conversation_id.in_(filters.excluded_conversation_ids))

        return query

    def query_memories(
            self,
            query_vector: list[float],
            top_k: int = 5,
            filters: MemoryQueryFilters | None = None,
            metric: str = "cosine",
        ) -> dict:
        query = (
            self.db.query(MessageEmbedding, Message, Conversation.user_id.label("owner_user_id"))
            .join(Message, Message.id == MessageEmbedding.message_id)
            .join(Conversation, Conversation.id == Message.conversation_id)
        )
        query = self._apply_filters(query, filters)
        query = self._apply_exclusions(query, filters)

        if metric == "l2":
            distance_expr = MessageEmbedding.embedding.l2_distance(query_vector)
        elif metric == "inner_product":
            distance_expr = MessageEmbedding.embedding.max_inner_product(query_vector)
        else:
            distance_expr = MessageEmbedding.embedding.cosine_distance(query_vector)

        if metric == "cosine" and filters and filters.min_similarity is not None:
            max_distance = 1.0 - filters.min_similarity
            query = query.filter(distance_expr <= max_distance)

        scored = query.add_columns(distance_expr.label("distance")).order_by(distance_expr).limit(top_k).all()

        matches = []
        for memory, message, owner_user_id, distance in scored:
            distance = float(distance)
            similarity = 1.0 - distance if metric == "cosine" else None

            matches.append(
                {
                    "id": str(memory.message_id),
                    "score": distance,
                    "similarity": similarity,
                    "metadata": {
                        "user_id": owner_user_id,
                        "conversation_id": message.conversation_id,
                        "created_at": message.created_at.isoformat(),
                        "action_date_start": message.action_date_start.isoformat() if message.action_date_start else None,
                        "action_date_end": message.action_date_end.isoformat() if message.action_date_end else None,
                        "action_date_source": message.action_date_source,
                        "labels": message.labels or "",
                        "memory_text": message.content,
                    },
                }
            )

        return {"matches": matches}
