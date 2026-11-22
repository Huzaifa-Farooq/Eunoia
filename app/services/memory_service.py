import re
from datetime import date

from sqlalchemy.orm import Session

from app.ai.embeddings import Embeddings
from app.ai.reranker import MemoryReranker
from app.core.logging import get_logger
from app.repositories.memory_vector_repository import MessageEmbeddingRepository
from app.models.message import AuthorType
from app.schemas.memory import DateRangeFilter, MemoryQueryFilters
from app.services.response_generator_service import ResponseGenerator
from app.schemas.status import status_label
from app.pipelines.query_parser.reminder_parser import describe_schedule

logger = get_logger(__name__)

# Tunable settings
CANDIDATES_PER_PATH = 30      # candidates pulled from EACH path (dense / lexical)
RRF_K = 60                    # standard Reciprocal Rank Fusion constant
MIN_PRIMARY_MATCHES = 3       # below this, the created_at date fallback also runs

# Cross-encoder (ms-marco) scores are raw logits: > 0 is usually "relevant".
# Log the scores for real queries, then tune these.
RECALL_RERANK_MIN = -9.0
SUMMARY_RERANK_MIN = -10.5
RECALL_MAX_RESULTS = 8
SUMMARY_MAX_RESULTS = 20
MAX_REMINDERS = 10            # reminders added to a date-range answer
MAX_REMINDER_TIMES = 10       # occurrences listed per reminder

_MONTHS = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_WEEKDAYS = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"

_DATE_PATTERNS = [
    r"\b(?:last|this|next|past|previous)\s+(?:week|weekend|month|year|" + _WEEKDAYS + r")\b",
    r"\b(?:today|yesterday|tomorrow|tonight)\b",
    r"\b\d+\s+(?:days?|weeks?|months?|years?)\s+ago\b",
    r"\b" + _MONTHS + r"\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?\b",
    r"\b\d{1,2}(?:st|nd|rd|th)?\s+" + _MONTHS + r"(?:,?\s+\d{4})?\b",
    r"\b(?:in|during|since|from|on)\s+" + _MONTHS + r"\b",
    r"\b\d{4}-\d{2}-\d{2}\b",
]

_FILLER_PATTERNS = [
    r"\bwhat (?:did|do|have) i (?:say|said|tell|told|mention|mentioned|note|noted|share|shared)(?: you| to you)?(?: about)?\b",
    r"\bdo you (?:remember|recall)(?: what| when| anything about)?\b",
    r"\b(?:can|could) you (?:please )?(?:remind me(?: about)?|tell me(?: about)?|recall|summari[sz]e)\b",
    r"\b(?:please )?(?:remind me(?: about)?|tell me(?: about)?|summari[sz]e)\b",
]

_FILLER_TOKENS = {
    # question / request words
    "what", "when", "where", "who", "whom", "which", "how", "why",
    "did", "do", "does", "done", "was", "were", "is", "are", "am", "be", "been",
    "have", "has", "had", "can", "could", "would", "will",
    "i", "me", "my", "mine", "we", "us", "our", "you", "your",
    "the", "a", "an", "of", "on", "in", "at", "for", "to", "from", "during", "about", "with",
    "and", "or", "all", "any", "anything", "everything", "something", "things", "thing", "stuff",
    "happen", "happened", "happening", "go", "went", "get", "got", "say", "said",
    "tell", "show", "list", "give", "summary", "summarize", "summarise", "recap", "overview",
    "remember", "recall", "note", "noted", "please", "that", "it", "up", "out", "need",
    # date words (the date itself is handled by the date filter)
    "today", "yesterday", "tomorrow", "tonight", "morning", "evening", "day", "days",
    "week", "weeks", "weekend", "month", "months", "year", "years",
    "last", "next", "this", "past", "ago", "time",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december",
}


def is_filler_query(text: str) -> bool:
    """True when nothing is left after removing question words and dates."""
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return not [t for t in tokens if t not in _FILLER_TOKENS and not t.isdigit()]


def clean_query(text: str) -> str:
    """
    Strip date phrases and recall filler ("what did I say about ...") so the
    embedding, keyword search and reranker see only the topical words.
    The original text is still what the LLM answers.
    """
    cleaned = (text or "").lower()
    for pattern in _DATE_PATTERNS + _FILLER_PATTERNS:
        cleaned = re.sub(pattern, " ", cleaned)
    cleaned = re.sub(r"[?!.,;:]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    # If cleaning removed everything meaningful, fall back to the original text.
    return cleaned if len(cleaned) >= 2 else (text or "").strip()


class MemoryService:
    def __init__(self, db: Session):
        self.db = db
        self.embedder = Embeddings()
        self.reranker = MemoryReranker()
        self.repository = MessageEmbeddingRepository(db)

    def is_memorable(self, message: str) -> bool:
        if not message:
            return False

        text = message.strip().lower()
        if len(text) < 3:
            return False

        to_skip = {
            "ok", "okay", "yes", "no", "thanks", "thank you",
            "hmm", "lol", "great", "fine",
        }
        return text not in to_skip

    def add_memory(self, memory_id: int, memory: str) -> bool:
        """Returns True if the memory was stored, False if it was skipped."""
        if not self.is_memorable(memory):
            return False

        vector = self.embedder.embed_text(memory)
        self.repository.upsert_memory(message_id=memory_id, embedding=vector)
        return True

    def delete_memory(self, memory_id: int):
        self.repository.delete_memory(memory_id)

    def _build_query_filters(
            self,
            user_id: int,
            conversation_id: int,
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
            min_similarity=None,   # no cosine cutoff: the reranker decides relevance
            labels=None,           # labels are not a hard filter anymore
            created_date_range=DateRangeFilter(date_from=created_date_from, date_to=created_date_to),
            action_date_range=DateRangeFilter(date_from=action_date_from, date_to=action_date_to),
            excluded_message_ids=exclude_message_ids or [],
            excluded_conversation_ids=exclude_conversation_ids or [],
        )

    @staticmethod
    def _rrf(dense: list[dict], lexical: list[dict]) -> list[dict]:
        """Reciprocal Rank Fusion: merge two ranked lists without comparing raw scores."""
        fused_scores: dict[str, float] = {}
        merged: dict[str, dict] = {}

        for source, results in (("dense", dense), ("lexical", lexical)):
            for rank, match in enumerate(results):
                mid = match["id"]
                fused_scores[mid] = fused_scores.get(mid, 0.0) + 1.0 / (RRF_K + rank + 1)
                if mid not in merged:
                    merged[mid] = {**match, "sources": [source]}
                else:
                    merged[mid]["sources"].append(source)
                    # Prefer the dense copy: it carries cosine "similarity".
                    if match.get("similarity") is not None:
                        merged[mid]["similarity"] = match["similarity"]
                        merged[mid]["score"] = match["score"]

        ordered = sorted(fused_scores, key=fused_scores.get, reverse=True)
        for mid in ordered:
            merged[mid]["rrf_score"] = fused_scores[mid]
        return [merged[mid] for mid in ordered]

    def _hybrid_search(
            self,
            search_text: str,
            filters: MemoryQueryFilters,
            top_k: int,
        ) -> list[dict]:
        vector = self.embedder.embed_text(search_text)
        dense = self.repository.query_memories(
            vector, top_k=CANDIDATES_PER_PATH, filters=filters
        )["matches"]
        lexical = self.repository.query_lexical(
            search_text, top_k=CANDIDATES_PER_PATH, filters=filters
        )["matches"]

        fused = self._rrf(dense, lexical)
        logger.info(
            "Hybrid search text='{}' dense={} lexical={} fused={}",
            search_text, len(dense), len(lexical), len(fused),
        )
        return fused[:top_k]

    def _search(
            self,
            search_text: str,
            user_id: int,
            conversation_id: int,
            top_k: int,
            exclude_message_ids: list[int] | None = None,
            exclude_conversation_ids: list[int] | None = None,
            created_date_from: str | None = None,
            created_date_to: str | None = None,
            action_date_from: str | None = None,
            action_date_to: str | None = None,
            timeline: bool = False,
        ) -> list[dict]:
        filters = self._build_query_filters(
            user_id=user_id,
            conversation_id=conversation_id,
            created_date_from=created_date_from,
            created_date_to=created_date_to,
            action_date_from=action_date_from,
            action_date_to=action_date_to,
            exclude_message_ids=exclude_message_ids,
            exclude_conversation_ids=exclude_conversation_ids,
        )
        if timeline:
            return self.repository.list_memories(filters, limit=top_k)["matches"]
        return self._hybrid_search(search_text, filters, top_k)

    def _query_relevant_memories(
            self,
            user_id: int,
            conversation_id: int,
            search_text: str,
            date_from: str | None = None,
            date_to: str | None = None,
            exclude_message_ids: list[int] | None = None,
            exclude_conversation_ids: list[int] | None = None,
            top_k: int = 30,
            timeline: bool = False,
        ) -> dict:
        """
        Date strategy (hard SQL filters, widening step by step):
          1. action date window
          2. + created_at window (if step 1 gave < MIN_PRIMARY_MATCHES)
          3. no date at all (if still nothing) -> flagged via date_fallback
             (never in timeline mode: "everything on April 1" must not return everything)
        """
        common = dict(
            search_text=search_text,
            user_id=user_id,
            conversation_id=conversation_id,
            top_k=top_k,
            exclude_message_ids=exclude_message_ids,
            exclude_conversation_ids=exclude_conversation_ids,
            timeline=timeline,
        )

        if not (date_from or date_to):
            return {
                "matches": self._search(**common),
                "date_filter_used": "none",
                "date_fallback": False,
            }

        primary = self._search(**common, action_date_from=date_from, action_date_to=date_to)
        if len(primary) >= MIN_PRIMARY_MATCHES:
            return {"matches": primary, "date_filter_used": "action_date", "date_fallback": False}

        by_created = self._search(**common, created_date_from=date_from, created_date_to=date_to)

        merged = list(primary)
        seen = {m["id"] for m in merged}
        for match in by_created:
            if match["id"] not in seen:
                merged.append(match)
                seen.add(match["id"])
        merged = merged[:top_k]

        if merged:
            used = "action_date_with_created_at_fallback" if primary else "created_at_fallback"
            return {"matches": merged, "date_filter_used": used, "date_fallback": False}

        if timeline:
            return {"matches": [], "date_filter_used": "none_found", "date_fallback": False}

        # Nothing in the requested window: search everything, but tell the user.
        open_matches = self._search(**common)
        return {
            "matches": open_matches,
            "date_filter_used": "no_date_fallback" if open_matches else "none_found",
            "date_fallback": bool(open_matches),
        }

    def _rerank_and_trim(
            self,
            rerank_text: str,
            matches: list[dict],
            min_score: float,
            max_results: int,
        ) -> list[dict]:
        if not matches:
            return []

        ranked = self.reranker.rerank(query_text=rerank_text, matches=matches)

        for m in ranked[:15]:
            logger.info(
                "candidate id={} sources={} rrf={:.4f} sim={} rerank={:.3f} text='{}'",
                m.get("id"),
                m.get("sources"),
                m.get("rrf_score", 0.0),
                None if m.get("similarity") is None else round(m["similarity"], 3),
                m["rerank"]["cross_encoder_score"],
                (m["metadata"].get("memory_text") or "")[:60],
            )

        kept = [m for m in ranked if m["rerank"]["cross_encoder_score"] > min_score]
        return kept[:max_results]

    def _reminders_in_range(
            self,
            user_id: int,
            date_from: str | None,
            date_to: str | None,
            search_text: str,
            timeline: bool,
            min_score: float,
        ) -> list[dict]:
        """The user's reminders that happen in the asked date range, each as
        {"reminder", "schedule", "occurrences"}. With a topic ("doctor next week"), only the
        reminders whose title matches it; a bare date question ("what's on next week") gets all."""
        if not (date_from or date_to):
            return []
        # imported here: ReminderService is only needed for date-range questions
        from app.services.reminder_service import ReminderService

        start = date.fromisoformat(date_from or date_to)
        end = date.fromisoformat(date_to or date_from)
        found = ReminderService(self.db).occurrences_between(user_id, start, end)
        if not found:
            return []

        items = [
            {
                "reminder": reminder,
                "schedule": describe_schedule({
                    "time_of_day": reminder.time_of_day,
                    "repeat_days": reminder.repeat_day_list,
                    "scheduled_date": reminder.scheduled_date,
                }),
                "occurrences": occurrences,
            }
            for reminder, occurrences in found
        ]
        if not timeline:
            candidates = [
                {"id": str(i), "metadata": {"memory_text": item["reminder"].title}} for i, item in enumerate(items)
            ]
            ranked = self.reranker.rerank(query_text=search_text, matches=candidates)
            items = [items[int(m["id"])] for m in ranked if m["rerank"]["cross_encoder_score"] > min_score]

        logger.info("Reminders in range {}..{}: {}", start, end, [i["reminder"].id for i in items])
        return items[:MAX_REMINDERS]

    @staticmethod
    def _reminder_line(item: dict) -> str:
        times = ", ".join(
            f"{o.scheduled_for:%a %d %b}: {o.status.value}" for o in item["occurrences"][:MAX_REMINDER_TIMES]
        )
        return f"- Reminder: {item['reminder'].title}, {item['schedule']} ({times})"

    def _run(
            self,
            mode: str,
            user_id: int,
            conversation_id: int,
            query_text: str,
            date_from: str | None,
            date_to: str | None,
            exclude_message_ids: list[int] | None,
            exclude_conversation_ids: list[int] | None,
            top_k: int,
        ) -> dict:
        search_text = clean_query(query_text)
        timeline = bool(date_from or date_to) and is_filler_query(search_text)
        logger.info("{} original='{}' cleaned='{}'", mode, query_text, search_text)
        logger.info(f"date_from: {date_from} date_to: {date_to}")

        retrieval = self._query_relevant_memories(
            user_id=user_id,
            conversation_id=conversation_id,
            search_text=search_text,
            date_from=date_from,
            date_to=date_to,
            exclude_message_ids=exclude_message_ids,
            exclude_conversation_ids=exclude_conversation_ids,
            timeline=timeline,
            top_k=top_k,
        )

        if mode == "recall":
            min_score, max_results = RECALL_RERANK_MIN, RECALL_MAX_RESULTS
            not_found = "I could not find relevant memories for that query."
        else:
            min_score, max_results = SUMMARY_RERANK_MIN, SUMMARY_MAX_RESULTS
            not_found = "I could not find enough memories to build a summary for that request."

        if timeline:
            matches = retrieval["matches"][:max_results]
            logger.info("Timeline mode: returning {}", matches)
        elif retrieval["date_filter_used"] == "action_date":
            matches = self.reranker.rerank(query_text=search_text, matches=retrieval["matches"])[:max_results]
            logger.info("date_filter_used mode: returning {}", matches)
        else:
            matches = self._rerank_and_trim(search_text, retrieval["matches"], min_score, max_results)
            logger.info("default mode: returning {}", matches)

        # Date-range questions also cover reminders in that range. A reminder made from a message
        # ("call mom every sunday at 5PM") is left out when that message is already in the answer.
        date_fallback = retrieval["date_fallback"]
        reminders = self._reminders_in_range(user_id, date_from, date_to, search_text, timeline, min_score)
        if reminders and date_fallback:
            matches, date_fallback = [], False  # the range has reminders: skip unrelated older memories
        matched_ids = {int(m["id"]) for m in matches}
        reminders = [r for r in reminders if r["reminder"].source_message_id not in matched_ids]

        diagnostics = {
            "date_filter_used": retrieval["date_filter_used"],
            "retrieval_stage": "hybrid",
            "candidates": len(retrieval["matches"]),
            "kept_after_rerank": len(matches),
            "reminders": len(reminders),
            "reranker": "cross_encoder",
        }

        if not matches and not reminders:
            return {
                "answer": not_found,
                "referenced_user_message_ids": [],
                "retrieval_diagnostics": diagnostics,
            }

        lines = [
            f"- ({(m['metadata'].get('created_at') or '')[:10]}) {m['metadata'].get('memory_text') or ''}"
            f" [{status_label(m['metadata'].get('status'))}]"
            for m in matches
        ] + [self._reminder_line(r) for r in reminders]

        ai_answer = None
        try:
            # The LLM gets the ORIGINAL question, not the cleaned one.
            ai_answer = ResponseGenerator().generate_answer(
                query_text=query_text, matches=matches, mode=mode, reminders=reminders
            )
        except Exception:
            logger.exception("ResponseGenerator failed; falling back to raw listing")

        header = "Here is what I recalled:" if mode == "recall" else "Here is a combined view of the most relevant memories:"
        answer = ai_answer or (header + "\n" + "\n".join(lines))

        if date_fallback:
            answer = "I found nothing from that time window, but here is something related:\n\n" + answer

        return {
            "answer": answer,
            "referenced_user_message_ids": [int(m["id"]) for m in matches],
            "retrieval_diagnostics": diagnostics,
        }

    def recall(
            self,
            user_id: int,
            conversation_id: int,
            query_text: str,
            labels: list[str] | None = None,        # kept for compatibility, unused
            min_similarity: float | None = None,    # kept for compatibility, unused
            date_from: str | None = None,
            date_to: str | None = None,
            exclude_message_ids: list[int] | None = None,
            exclude_conversation_ids: list[int] | None = None,
            top_k: int = 30,
        ) -> dict:
        return self._run(
            "recall", user_id, conversation_id, query_text,
            date_from, date_to, exclude_message_ids, exclude_conversation_ids, top_k,
        )

    def summarize(
            self,
            user_id: int,
            conversation_id: int,
            query_text: str,
            labels: list[str] | None = None,        # kept for compatibility, unused
            min_similarity: float | None = None,    # kept for compatibility, unused
            date_from: str | None = None,
            date_to: str | None = None,
            exclude_message_ids: list[int] | None = None,
            exclude_conversation_ids: list[int] | None = None,
            top_k: int = 50,
        ) -> dict:
        return self._run(
            "summarize", user_id, conversation_id, query_text,
            date_from, date_to, exclude_message_ids, exclude_conversation_ids, top_k,
        )
