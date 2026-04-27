from datetime import date, datetime, time, timedelta

from app.db.session import SessionLocal
from app.models.agent import Agent
from app.models.conversation import Conversation
from app.models.message import AuthorType, Message, MessageType
from app.models.memory_vector import MessageEmbedding
from app.models.user import User
from app.pipelines.query_parser.query_parser import parse_query
from app.services.message_service import MessageService


SAMPLE_MESSAGES = [
    # Work / engineering cluster (clear entities + deliverables)
    {"content": "On March 1 2026 we agreed to migrate billing-api-v2 with cursor pagination and idempotency keys.", "created_at": "2026-03-01T09:15:00", "intent": "memorize"},
    {"content": "On March 3 2026 Farhan requested OpenAPI examples for invoice-webhook and refund-webhook payloads.", "created_at": "2026-03-03T11:10:00", "intent": "memorize"},
    {"content": "On March 5 2026 sprint goal was cut p95 latency from 420ms to under 250ms for /transactions/search.", "created_at": "2026-03-05T10:30:00", "intent": "memorize"},
    {"content": "On March 8 2026 action item: add Redis cache for exchange-rate-service with TTL 15 minutes.", "created_at": "2026-03-08T16:00:00", "intent": "memorize"},
    {"content": "Recall what I said about billing-api-v2, cursor pagination, and idempotency keys.", "created_at": "2026-03-09T12:20:00", "intent": "recall"},

    # Health / personal routine cluster
    {"content": "On March 12 2026 dentist follow-up is scheduled for April 28 at 3 PM at SmileCare DHA.", "created_at": "2026-03-12T08:45:00", "intent": "memorize"},
    {"content": "On March 14 2026 doctor advised vitamin D 2000 IU after breakfast and 30-minute evening walk.", "created_at": "2026-03-14T19:10:00", "intent": "memorize"},
    {"content": "On March 16 2026 gym routine changed to Tuesday and Thursday at 7 PM.", "created_at": "2026-03-16T20:00:00", "intent": "memorize"},
    {"content": "Summarize my health updates from this month.", "created_at": "2026-03-18T09:15:00", "intent": "summarize"},

    # Finance cluster
    {"content": "On April 1 2026 I paid internet bill 4,950 PKR and electricity bill 8,420 PKR.", "created_at": "2026-04-01T09:00:00", "intent": "memorize"},
    {"content": "On April 4 2026 rent transfer of 65,000 PKR sent via HBL to landlord account ending 1182.", "created_at": "2026-04-04T18:15:00", "intent": "memorize"},
    {"content": "On April 7 2026 bank statement mismatch noted for transaction reference TXN-7741.", "created_at": "2026-04-07T12:05:00", "intent": "memorize"},
    {"content": "Recall my finance tasks from this month including bill amounts and TXN-7741.", "created_at": "2026-04-08T10:25:00", "intent": "recall"},

    # Family / travel cluster
    {"content": "On April 10 2026 Sara dinner moved to Saturday night at 8 PM at Spice Bazaar.", "created_at": "2026-04-10T20:10:00", "intent": "memorize"},
    {"content": "On April 12 2026 Lahore trip checklist includes CNIC, hotel voucher, and train ticket KHI-LHR.", "created_at": "2026-04-12T22:30:00", "intent": "memorize"},
    {"content": "On April 14 2026 dad medicine refill reminder set for April 30.", "created_at": "2026-04-14T07:40:00", "intent": "memorize"},
    {"content": "Recall reminders I added for family this month.", "created_at": "2026-04-15T18:00:00", "intent": "recall"},

    # Knowledge / study cluster
    {"content": "On April 17 2026 I finished chapter 4 of distributed systems and wrote notes on consensus tradeoffs.", "created_at": "2026-04-17T16:55:00", "intent": "memorize"},
    {"content": "On April 19 2026 interview prep topics: CAP theorem, outbox pattern, and saga orchestration.", "created_at": "2026-04-19T21:20:00", "intent": "memorize"},
    {"content": "Recall what I stored about interview prep and distributed systems topics.", "created_at": "2026-04-20T08:45:00", "intent": "recall"},

    # Future-dated upcoming tasks to showcase home screen and action_date filtering
    {"content": "On May 1 2026 submit internship final report PDF to portal by 11:00 AM.", "created_at": "2026-04-21T10:10:00", "intent": "memorize"},
    {"content": "On May 2 2026 call bank helpline about TXN-7741 dispute and request reversal.", "created_at": "2026-04-22T12:00:00", "intent": "memorize"},
    {"content": "On May 3 2026 buy groceries: rice, eggs, spinach, yogurt, and olive oil.", "created_at": "2026-04-23T19:25:00", "intent": "memorize"},
    {"content": "On May 4 2026 schedule project demo rehearsal with Ahmed and Farhan at 2 PM.", "created_at": "2026-04-24T09:30:00", "intent": "memorize"},
    {"content": "On May 6 2026 renew car registration before 5 PM at civic center counter 3.", "created_at": "2026-04-25T14:20:00", "intent": "memorize"},

    # Date-aware summary prompts aligned with parser-supported phrases
    {"content": "Summarize my work updates from April 1 to April 20.", "created_at": "2026-04-25T22:30:00", "intent": "summarize"},
    {"content": "Summarize everything I memorized in the last two weeks.", "created_at": "2026-04-26T10:10:00", "intent": "summarize"},
    {"content": "Recall what I planned for next week.", "created_at": "2026-04-26T18:05:00", "intent": "recall"},
]


def ensure_user(session, user_id: int) -> User:
    user = session.query(User).filter(User.id == user_id).first()
    if user:
        return user

    user = User(
        id=user_id,
        name=f"Sample User {user_id}",
        email=f"sample_user_{user_id}@example.com",
        hashed_password=None,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def ensure_agent(session, agent_id: int) -> Agent:
    agent = session.query(Agent).filter(Agent.id == agent_id).first()
    if agent:
        return agent

    agent = Agent(
        id=agent_id,
        name="Default Agent",
        system_prompt="You are a helpful assistant.",
    )
    session.add(agent)
    session.commit()
    session.refresh(agent)
    return agent


def ensure_conversation(session, user_id: int, agent_id: int, conversation_id: int | None) -> Conversation:
    if conversation_id is not None:
        conversation = session.query(Conversation).filter(Conversation.id == conversation_id).first()
        if conversation:
            return conversation

    conversation = session.query(Conversation).filter(Conversation.user_id == user_id).first()
    if conversation:
        return conversation

    conversation = Conversation(user_id=user_id, agent_id=agent_id)
    if conversation_id is not None:
        conversation.id = conversation_id

    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return conversation


def resolve_seed_action_dates(content: str, created_at: datetime) -> tuple[datetime, datetime, str]:
    parsed = parse_query(content)
    parsed_date = parsed.get("date") or {}
    if parsed_date.get("matched"):
        date_from = parsed_date.get("date_from")
        date_to = parsed_date.get("date_to")
        from_value = date.fromisoformat(date_from) if date_from else created_at.date()
        to_value = date.fromisoformat(date_to) if date_to else from_value
        return (
            datetime.combine(from_value, time.min),
            datetime.combine(to_value, time.max),
            "seed_extracted",
        )

    # Keep seeded timelines coherent with created_at for retrospective recall demos.
    return created_at, created_at, "seed_default_created_at"


def clear_conversation_messages(session, conversation_id: int) -> int:
    message_ids = [
        message_id
        for (message_id,) in session.query(Message.id)
        .filter(Message.conversation_id == conversation_id)
        .all()
    ]

    if not message_ids:
        return 0

    session.query(MessageEmbedding).filter(
        MessageEmbedding.message_id.in_(message_ids)
    ).delete(synchronize_session=False)

    deleted_count = session.query(Message).filter(
        Message.id.in_(message_ids)
    ).delete(synchronize_session=False)

    session.commit()
    return deleted_count


def seed_messages(user_id: int, agent_id: int, conversation_id: int | None) -> None:
    session = SessionLocal()
    try:
        user = ensure_user(session, user_id)
        agent = ensure_agent(session, agent_id)
        conversation = ensure_conversation(session, user.id, agent.id, conversation_id)

        message_service = MessageService(session)
        inserted_user = 0
        inserted_agent = 0

        cleared = clear_conversation_messages(session, conversation.id)
        print(f"Cleared {cleared} existing messages in conversation_id={conversation.id}.")

        for item in SAMPLE_MESSAGES:
            created_at = datetime.fromisoformat(item["created_at"])
            operation = item["intent"]

            agent_message = message_service.send_message(
                conversation_id=conversation.id,
                user_id=user.id,
                operation=operation,
                user_text=item["content"],
                audio_file=None,
            )

            user_message = session.query(Message).filter(
                Message.id == agent_message.in_reply_to_message_id
            ).first()

            if user_message is None:
                raise RuntimeError("Seeding flow error: user message not found for agent reply")

            # Keep chronological sample dates while preserving generated content from actual flow.
            user_message.created_at = created_at
            agent_message.created_at = created_at + timedelta(minutes=1)

            # Align fallback action-date values with seeded timeline for retrospective queries.
            if operation == "memorize" and user_message.action_date_source == "defaulted_current_date":
                action_start, action_end, action_source = resolve_seed_action_dates(
                    content=item["content"],
                    created_at=created_at,
                )
                user_message.action_date_start = action_start
                user_message.action_date_end = action_end
                user_message.action_date_source = action_source

            session.flush()
            inserted_user += 1
            inserted_agent += 1

        session.commit()

        print(
            f"Inserted {inserted_user} user messages and {inserted_agent} agent responses "
            f"({inserted_user + inserted_agent} total) in conversation_id={conversation.id} "
            f"for user_id={user.id}."
        )
        print("Operations inserted: memorize, recall, summarize (with action-date metadata).")
    finally:
        session.close()


if __name__ == "__main__":
    seed_messages(
        user_id=2,
        agent_id=1,
        conversation_id=3,
    )
