import argparse
from datetime import datetime

from app.ai.classifier import MessageClassifier
from app.ai.embeddings import Embeddings
from app.db.session import SessionLocal
from app.models.agent import Agent
from app.models.conversation import Conversation
from app.models.message import AuthorType, Message, MessageType
from app.models.memory_vector import MessageEmbedding
from app.models.user import User


SAMPLE_MESSAGES = [
    {"content": "I had coffee with Ahmed and discussed project timelines.", "created_at": "2026-03-01T09:15:00", "intent": "memorize"},
    {"content": "Please recall what I said about timelines.", "created_at": "2026-03-02T11:45:00", "intent": "recall"},
    {"content": "Summarize my activities from last week.", "created_at": "2026-03-03T16:10:00", "intent": "summarize"},
    {"content": "Booked dentist appointment for next Monday at 3 PM.", "created_at": "2026-03-05T13:05:00", "intent": "memorize"},
    {"content": "Mom's birthday gift idea is a smartwatch.", "created_at": "2026-03-08T20:40:00", "intent": "memorize"},
    {"content": "Need to renew car registration before month end.", "created_at": "2026-03-11T08:25:00", "intent": "memorize"},
    {"content": "Transferred rent payment and updated monthly budget sheet.", "created_at": "2026-03-13T18:30:00", "intent": "memorize"},
    {"content": "Gym session moved to Tuesday evening because of meetings.", "created_at": "2026-03-15T07:50:00", "intent": "memorize"},
    {"content": "Team demo is scheduled for March 20 at 2 PM.", "created_at": "2026-03-17T10:05:00", "intent": "memorize"},
    {"content": "Remember to buy protein powder and vitamin D.", "created_at": "2026-03-19T21:12:00", "intent": "memorize"},
    {"content": "Summarize my health updates this month.", "created_at": "2026-03-20T22:00:00", "intent": "summarize"},
    {"content": "Recall what I noted about team demo dates.", "created_at": "2026-03-21T11:20:00", "intent": "recall"},
    {"content": "Finished chapter 4 of distributed systems notes.", "created_at": "2026-03-24T19:45:00", "intent": "memorize"},
    {"content": "Booked tickets for Friday movie night with cousins.", "created_at": "2026-03-27T17:35:00", "intent": "memorize"},
    {"content": "Water filter replacement due by the first week of April.", "created_at": "2026-03-30T08:05:00", "intent": "memorize"},
    {"content": "I paid internet and electricity bills this morning.", "created_at": "2026-04-01T09:00:00", "intent": "memorize"},
    {"content": "Need to prepare interview questions for backend role.", "created_at": "2026-04-03T14:15:00", "intent": "memorize"},
    {"content": "Recall my finance-related tasks from this month.", "created_at": "2026-04-04T15:25:00", "intent": "recall"},
    {"content": "Dinner with Sara moved to Saturday night.", "created_at": "2026-04-06T20:10:00", "intent": "memorize"},
    {"content": "Summarize all work notes from early April.", "created_at": "2026-04-08T09:35:00", "intent": "summarize"},
    {"content": "Bought noise-cancelling headphones for focused study.", "created_at": "2026-04-10T13:40:00", "intent": "memorize"},
    {"content": "Client call outcomes: revise API contract and add pagination.", "created_at": "2026-04-12T11:30:00", "intent": "memorize"},
    {"content": "Dad's medicine refill needed by next Tuesday.", "created_at": "2026-04-14T07:40:00", "intent": "memorize"},
    {"content": "Recall reminders I added for family this month.", "created_at": "2026-04-15T18:00:00", "intent": "recall"},
    {"content": "Completed sprint retro notes and action items.", "created_at": "2026-04-17T16:55:00", "intent": "memorize"},
    {"content": "Added 30-minute evening walk to weekday routine.", "created_at": "2026-04-19T21:20:00", "intent": "memorize"},
    {"content": "Summarize everything I memorized in the last two weeks.", "created_at": "2026-04-21T10:10:00", "intent": "summarize"},
    {"content": "Need to call bank about credit card statement mismatch.", "created_at": "2026-04-22T12:00:00", "intent": "memorize"},
    {"content": "Bought groceries: rice, eggs, spinach, and yogurt.", "created_at": "2026-04-23T19:25:00", "intent": "memorize"},
    {"content": "Recall what I stored about interview prep.", "created_at": "2026-04-24T08:45:00", "intent": "recall"},
    {"content": "Finalized travel checklist for Lahore trip next month.", "created_at": "2026-04-25T22:30:00", "intent": "memorize"},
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


def upsert_embedding(session, message_id: int, vector: list[float]) -> None:
    row = session.query(MessageEmbedding).filter(MessageEmbedding.message_id == message_id).first()
    if row is None:
        row = MessageEmbedding(message_id=message_id, embedding=vector)
        session.add(row)
    else:
        row.embedding = vector


def seed_messages(user_id: int, agent_id: int, conversation_id: int | None) -> None:
    session = SessionLocal()
    try:
        user = ensure_user(session, user_id)
        agent = ensure_agent(session, agent_id)
        conversation = ensure_conversation(session, user.id, agent.id, conversation_id)

        embedder = Embeddings()
        classifier = MessageClassifier()
        inserted = 0

        for item in SAMPLE_MESSAGES:
            created_at = datetime.fromisoformat(item["created_at"])
            predicted_labels = classifier.get_category_labels(item["content"], min_score=0.35, top_k=3)
            labels_value = ",".join(predicted_labels) if predicted_labels else "personal"

            message = Message(
                conversation_id=conversation.id,
                author_type=AuthorType.USER,
                content=item["content"],
                message_type=MessageType.TEXT,
                intent=item["intent"],
                labels=labels_value,
                created_at=created_at,
                audio_file_id=None,
                in_reply_to_message_id=None,
            )
            session.add(message)
            session.flush()

            vector = embedder.embed_text(item["content"])
            upsert_embedding(session, message.id, vector)
            inserted += 1

        session.commit()

        print(
            f"Inserted {inserted} messages in conversation_id={conversation.id} "
            f"for user_id={user.id}."
        )
        print("Intents inserted: memorize, recall, summarize (with custom created_at values).")
    finally:
        session.close()


if __name__ == "__main__":
    seed_messages(user_id=1, agent_id=1, conversation_id=2)
