from sqlalchemy.orm import Session

from app.ai.embeddings import Embeddings
from app.ai.reranker import MemoryReranker
from app.repositories.memory_vector_repository import MessageEmbeddingRepository
from app.models.message import AuthorType
from app.schemas.memory import DateRangeFilter, MemoryQueryFilters


class MemoryService:
    def __init__(self, db: Session):
        self.embedder = Embeddings()
        self.reranker = MemoryReranker()
        self.repository = MessageEmbeddingRepository(db)

    def _rerank_matches(self, query_text: str, matches: list[dict]) -> list[dict]:
        if not matches:
            return matches
        return self.reranker.rerank(query_text=query_text, matches=matches)

    def is_memorable(self, message: str) -> bool:
        if not message:
            return False

        text = message.strip().lower()

        if len(text) < 8:
            return False

        to_skip = {
            "ok", "okay", "yes", "no", "thanks", "thank you",
            "hmm", "lol", "great", "fine"
        }

        if text in to_skip:
            return False

        words = text.split()
        if len(words) < 3:
            return False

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
            created_date_from: str | None = None,
            created_date_to: str | None = None,
            action_date_from: str | None = None,
            action_date_to: str | None = None,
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
            created_date_range=DateRangeFilter(date_from=created_date_from, date_to=created_date_to),
            action_date_range=DateRangeFilter(date_from=action_date_from, date_to=action_date_to),
            excluded_message_ids=exclude_message_ids or [],
            excluded_conversation_ids=exclude_conversation_ids or [],
        )

    def _query_with_similarity_stages(
            self,
            user_id: int,
            conversation_id: int,
            query_text: str,
            labels: list[str] | None = None,
            min_similarity: float | None = None,
            created_date_from: str | None = None,
            created_date_to: str | None = None,
            action_date_from: str | None = None,
            action_date_to: str | None = None,
            exclude_message_ids: list[int] | None = None,
            exclude_conversation_ids: list[int] | None = None,
            top_k: int = 20,
        ) -> tuple[list[dict], str]:
        stages = [(min_similarity, "strict")]
        if min_similarity is not None:
            stages.append((max(min_similarity - 0.15, 0.25), "relaxed"))
            stages.append((None, "no_threshold"))

        for stage_similarity, stage_name in stages:
            filters = self._build_query_filters(
                user_id=user_id,
                conversation_id=conversation_id,
                labels=labels,
                min_similarity=stage_similarity,
                created_date_from=created_date_from,
                created_date_to=created_date_to,
                action_date_from=action_date_from,
                action_date_to=action_date_to,
                exclude_message_ids=exclude_message_ids,
                exclude_conversation_ids=exclude_conversation_ids,
            )
            matches = self.query_memories(query=query_text, top_k=top_k, filters=filters)
            if matches:
                return matches, stage_name

        return [], "none"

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
        ) -> dict:
        if date_from or date_to:
            matches, stage = self._query_with_similarity_stages(
                user_id=user_id,
                conversation_id=conversation_id,
                query_text=query_text,
                labels=labels,
                min_similarity=min_similarity,
                action_date_from=date_from,
                action_date_to=date_to,
                exclude_message_ids=exclude_message_ids,
                exclude_conversation_ids=exclude_conversation_ids,
                top_k=top_k,
            )
            min_primary_matches = min(3, top_k)
            if len(matches) >= min_primary_matches:
                return {
                    "matches": matches,
                    "date_filter_used": "action_date",
                    "retrieval_stage": stage,
                }

            fallback_matches, fallback_stage = self._query_with_similarity_stages(
                user_id=user_id,
                conversation_id=conversation_id,
                query_text=query_text,
                labels=labels,
                min_similarity=min_similarity,
                created_date_from=date_from,
                created_date_to=date_to,
                exclude_message_ids=exclude_message_ids,
                exclude_conversation_ids=exclude_conversation_ids,
                top_k=top_k,
            )

            if matches and fallback_matches:
                merged_matches = matches.copy()
                seen_ids = {match.get("id") for match in merged_matches}
                for fallback in fallback_matches:
                    if fallback.get("id") in seen_ids:
                        continue
                    merged_matches.append(fallback)
                    seen_ids.add(fallback.get("id"))
                    if len(merged_matches) >= top_k:
                        break

                return {
                    "matches": merged_matches[:top_k],
                    "date_filter_used": "action_date_with_created_at_fallback",
                    "retrieval_stage": f"{stage}+{fallback_stage}",
                }

            if matches:
                return {
                    "matches": matches,
                    "date_filter_used": "action_date",
                    "retrieval_stage": stage,
                }

            return {
                "matches": fallback_matches,
                "date_filter_used": "created_at_fallback",
                "retrieval_stage": fallback_stage,
            }

        matches, stage = self._query_with_similarity_stages(
            user_id=user_id,
            conversation_id=conversation_id,
            query_text=query_text,
            labels=labels,
            min_similarity=min_similarity,
            exclude_message_ids=exclude_message_ids,
            exclude_conversation_ids=exclude_conversation_ids,
            top_k=top_k,
        )
        return {
            "matches": matches,
            "date_filter_used": "none",
            "retrieval_stage": stage,
        }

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
        retrieval = self._query_relevant_memories(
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
        matches = self._rerank_matches(query_text=query_text, matches=retrieval["matches"])

        if not matches:
            return {
                "answer": "I could not find relevant memories for that query in the selected time window.",
                "referenced_user_message_ids": [],
                "retrieval_diagnostics": {
                    "date_filter_used": retrieval["date_filter_used"],
                    "retrieval_stage": retrieval["retrieval_stage"],
                    "reranked": True,
                    "reranker": "cross_encoder",
                },
            }

        preview_lines = [
            f"- ({(match.get('metadata') or {}).get('created_at', '')[:10]}) {(match.get('metadata') or {}).get('memory_text', '')}"
            for match in matches[:top_k]
        ]

        return {
            "answer": "Here is what I recalled:\n" + "\n".join(preview_lines),
            "referenced_user_message_ids": [int(match.get("id")) for match in matches[:top_k]],
            "retrieval_diagnostics": {
                "date_filter_used": retrieval["date_filter_used"],
                "retrieval_stage": retrieval["retrieval_stage"],
                "reranked": True,
                "reranker": "cross_encoder",
            },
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
        retrieval = self._query_relevant_memories(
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
        matches = self._rerank_matches(query_text=query_text, matches=retrieval["matches"])

        if not matches:
            return {
                "answer": "I could not find enough memories to build a summary for that request.",
                "referenced_user_message_ids": [],
                "retrieval_diagnostics": {
                    "date_filter_used": retrieval["date_filter_used"],
                    "retrieval_stage": retrieval["retrieval_stage"],
                    "reranked": True,
                    "reranker": "cross_encoder",
                },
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
            "retrieval_diagnostics": {
                "date_filter_used": retrieval["date_filter_used"],
                "retrieval_stage": retrieval["retrieval_stage"],
                "reranked": True,
                "reranker": "cross_encoder",
            },
        }

    def delete_memory(self, memory_id: int):
        self.repository.delete_memory(memory_id)
