from sqlalchemy.orm import Session

from app.ai.embeddings import Embeddings
from app.repositories.memory_vector_repository import MessageEmbeddingRepository
from app.models.message import AuthorType
from app.schemas.memory import DateRangeFilter, MemoryQueryFilters


class MemoryService:
    def __init__(self, db: Session):
        self.embedder = Embeddings()
        self.repository = MessageEmbeddingRepository(db)

    def is_memorable(self, message: str) -> bool:
        # TODO: implement actual logic to determine if a message is memorable
        return True

    def add_memory(self, memory_id: int, memory: str):
        if not self.is_memorable(memory):
            return

        vector = self.embedder.embed_text(memory)
        self.repository.upsert_memory(
            message_id=memory_id,
            embedding=vector,
        )

    def query_memories(
            self,
            query: str,
            top_k: int = 5,
            filters: MemoryQueryFilters | None = None,
        ) -> list[dict]:
        vector = self.embedder.embed_text(query)
        results = self.repository.query_memories(vector, top_k=top_k, filters=filters)
        return results['matches']

    def _build_query_filters(
            self,
            user_id: int,
            conversation_id: int,
            labels: list[str] | None = None,
            min_similarity: float | None = None,
            date_from: str | None = None,
            date_to: str | None = None,
            exclude_message_ids: list[int] | None = None,
            exclude_conversation_ids: list[int] | None = None,
        ) -> MemoryQueryFilters:
        return MemoryQueryFilters(
            user_id=user_id,
            conversation_id=conversation_id,
            author_type=AuthorType.USER,
            intent="memorize",
            min_similarity=min_similarity,
            labels=", ".join(labels) if labels else None,
            date_range=DateRangeFilter(date_from=date_from, date_to=date_to),
            excluded_message_ids=exclude_message_ids or [],
            excluded_conversation_ids=exclude_conversation_ids or [],
        )

    def _query_relevant_memories(
            self,
            user_id: int,
            conversation_id: int,
            query_text: str,
            labels: list[str] | None = None,
            min_similarity: float | None = None,
            date_from: str | None = None,
            date_to: str | None = None,
            exclude_message_ids: list[int] | None = None,
            exclude_conversation_ids: list[int] | None = None,
            top_k: int = 20,
        ) -> list[dict]:
        # Adaptive retrieval stages improve recall for generic prompts such as
        # "what did I say last week" while preserving precision when possible.
        stages: list[float | None] = [min_similarity]
        if min_similarity is not None:
            stages.append(max(min_similarity - 0.15, 0.25))
            stages.append(None)

        for stage_similarity in stages:
            filters = self._build_query_filters(
                user_id=user_id,
                conversation_id=conversation_id,
                labels=labels,
                min_similarity=stage_similarity,
                date_from=date_from,
                date_to=date_to,
                exclude_message_ids=exclude_message_ids,
                exclude_conversation_ids=exclude_conversation_ids,
            )
            matches = self.query_memories(query=query_text, top_k=top_k, filters=filters)
            if matches:
                return matches

        return []

    def recall(
            self,
            user_id: int,
            conversation_id: int,
            query_text: str,
            labels: list[str] | None = None,
            min_similarity: float = 0.5,
            date_from: str | None = None,
            date_to: str | None = None,
            exclude_message_ids: list[int] | None = None,
            exclude_conversation_ids: list[int] | None = None,
            top_k: int = 20,
        ) -> dict:
        matches = self._query_relevant_memories(
            user_id=user_id,
            conversation_id=conversation_id,
            query_text=query_text,
            labels=labels,
            min_similarity=min_similarity,
            date_from=date_from,
            date_to=date_to,
            exclude_message_ids=exclude_message_ids,
            exclude_conversation_ids=exclude_conversation_ids,
            top_k=top_k,
        )

        if not matches:
            return {
                "answer": "I could not find relevant memories for that query in the selected time window.",
                "referenced_user_message_ids": [],
            }

        preview_lines = [
            f"- ({(match.get('metadata') or {}).get('created_at', '')[:10]}) {(match.get('metadata') or {}).get('memory_text', '')}"
            for match in matches[:top_k]
        ]

        return {
            "answer": "Here is what I recalled:\n" + "\n".join(preview_lines),
            "referenced_user_message_ids": [int(match.get("id")) for match in matches[:top_k]],
        }

    def summarize(
            self,
            user_id: int,
            conversation_id: int,
            query_text: str,
            labels: list[str] | None = None,
            min_similarity: float = 0.5,
            date_from: str | None = None,
            date_to: str | None = None,
            exclude_message_ids: list[int] | None = None,
            exclude_conversation_ids: list[int] | None = None,
            top_k: int = 50,
        ) -> dict:
        matches = self._query_relevant_memories(
            user_id=user_id,
            conversation_id=conversation_id,
            query_text=query_text,
            labels=labels,
            min_similarity=min_similarity,
            date_from=date_from,
            date_to=date_to,
            exclude_message_ids=exclude_message_ids,
            exclude_conversation_ids=exclude_conversation_ids,
            top_k=top_k,
        )

        if not matches:
            return {
                "answer": "I could not find enough memories to build a summary for that request.",
                "referenced_user_message_ids": [],
            }

        combined_lines = []
        referenced_ids: list[int] = []
        for match in matches[:top_k]:
            metadata = match.get("metadata") or {}
            message_text = metadata.get("memory_text") or ""
            created_at = metadata.get("created_at") or ""
            if message_text:
                combined_lines.append(f"- ({created_at[:10]}) {message_text}")
            referenced_ids.append(int(match.get("id")))

        return {
            "answer": "Here is a combined view of the most relevant memories:\n" + "\n".join(combined_lines),
            "referenced_user_message_ids": referenced_ids,
        }

    def delete_memory(self, memory_id: int):
        self.repository.delete_memory(memory_id)
