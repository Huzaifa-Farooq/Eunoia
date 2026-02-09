from sqlalchemy.orm import Session
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository
from app.models.message import Message, AuthorType
from app.ai.classifier import MessageClassifier
from app.ai.agent import Agent


class MessageService:
    def __init__(self, db: Session):
        self.convo_repo = ConversationRepository(db)
        self.msg_repo = MessageRepository(db)
        self.classifier = MessageClassifier()
        self.agent = Agent()

    def get_messages(self, conversation_id: int, limit: int = 10, offset: int = 0) -> list[Message]:
        return self.msg_repo.list_by_conversation(conversation_id, limit, offset)
    
    def delete_message(self, message_id: int, conversation_id: int) -> bool:
        # TODO - implement delete logic
        return self.msg_repo.delete_message(message_id, conversation_id)

    def send_message(self, conversation_id: int, user_id: int, user_text: str) -> Message:
        # get labels/categories
        labels = self.classifier.get_category_labels(user_text)

        # Save user message
        self.msg_repo.add_message(conversation_id, AuthorType.USER, user_text, labels=labels)

        # Ask the agent
        agent_reply = self.agent.respond(conversation_id, user_id, labels)

        # Save agent response
        msg = self.msg_repo.add_message(conversation_id, AuthorType.AGENT, agent_reply, labels)

        return msg
