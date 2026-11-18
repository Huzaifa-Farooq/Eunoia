import re
from datetime import date, datetime, time
 
from sqlalchemy import func, literal_column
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

        action_date_range = filters.action_date_range
        created_date_range = filters.created_date_range
        # (action date overlaps the window) OR (created_at falls inside the window)
        if action_date_range and (action_date_range.date_from or action_date_range.date_to):
            print(action_date_range)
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
                
        elif created_date_range and (created_date_range.date_from or created_date_range.date_to):
            print(created_date_range)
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

        return query

    def _apply_exclusions(self, query, filters: MemoryQueryFilters | None):
        if not filters:
            return query

        if filters.excluded_message_ids:
            query = query.filter(~Message.id.in_(filters.excluded_message_ids))

        if filters.excluded_conversation_ids:
            query = query.filter(~Message.conversation_id.in_(filters.excluded_conversation_ids))

        # message does not ends with '?'
        query = query.filter(~Message.content.endswith('?'))

        return query

    def list_memories(self, filters: MemoryQueryFilters | None = None, limit: int = 50) -> dict:
        """No ranking: every memory that passes the filters, oldest event first."""
        rows = (
            self._base_query(filters)
            .order_by(Message.action_date_start.asc().nulls_last(), Message.created_at.asc())
            .limit(limit)
            .all()
        )
        return {
            "matches": [
                self._to_match(memory, message, owner)
                for memory, message, owner in rows
            ]
        }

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
                        "status": message.status or "not_started",
                    },
                }
            )

        return {"matches": matches}

    def query_lexical(
            self,
            query_text: str,
            top_k: int = 30,
            filters: MemoryQueryFilters | None = None,
        ) -> dict:
        """Keyword (PostgreSQL full-text) retrieval, ranked with ts_rank_cd."""
        or_query = self._to_or_query(query_text)
        if not or_query:
            return {"matches": []}
 
        # ::regconfig keeps the expression identical to the GIN index
        # (and works with drivers that bind parameters server-side).
        config = literal_column("'english'::regconfig")
        tsv = func.to_tsvector(config, Message.content)
        tsq = func.to_tsquery(config, or_query)
        rank = func.ts_rank_cd(tsv, tsq)
 
        rows = (
            self._base_query(filters)
            .filter(tsv.op("@@")(tsq))
            .add_columns(rank.label("rank"))
            .order_by(rank.desc())
            .limit(top_k)
            .all()
        )
 
        return {
            "matches": [
                self._to_match(memory, message, owner_user_id)
                for memory, message, owner_user_id, _ in rows
            ]
        }

    def _base_query(self, filters: MemoryQueryFilters | None):
        """Shared join + filters so dense and lexical paths behave identically."""
        query = (
            self.db.query(MessageEmbedding, Message, Conversation.user_id.label("owner_user_id"))
            .join(Message, Message.id == MessageEmbedding.message_id)
            .join(Conversation, Conversation.id == Message.conversation_id)
        )
        query = self._apply_filters(query, filters)
        return self._apply_exclusions(query, filters)
 
    @staticmethod
    def _to_match(memory, message, owner_user_id, distance: float | None = None) -> dict:
        return {
            "id": str(memory.message_id),
            "score": distance,
            "similarity": None if distance is None else 1.0 - float(distance),
            "metadata": {
                "user_id": owner_user_id,
                "conversation_id": message.conversation_id,
                "created_at": message.created_at.isoformat(),
                "action_date_start": message.action_date_start.isoformat() if message.action_date_start else None,
                "action_date_end": message.action_date_end.isoformat() if message.action_date_end else None,
                "action_date_source": message.action_date_source,
                "labels": message.labels or "",
                "memory_text": message.content,
                "status": message.status or "not_started",
            },
        }
 
    @staticmethod
    def _to_or_query(text: str) -> str:
        """
        Build a safe tsquery with OR semantics.
        Natural-language questions rarely contain only words that all appear in a
        memory, so the default AND semantics are too strict. Keeping only
        [a-z0-9] tokens also prevents tsquery syntax injection.
        """
        tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
        return " | ".join(dict.fromkeys(tokens))
 