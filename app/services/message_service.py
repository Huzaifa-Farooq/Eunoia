from sqlalchemy.orm import Session
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository
from app.models.message import Message, AuthorType
# from app.ai.agent import Agent  # your LLM wrapper


class MessageService:
    def __init__(self, db: Session):
        self.convo_repo = ConversationRepository(db)
        self.msg_repo = MessageRepository(db)
        # self.agent = Agent()

    def get_messages(self, conversation_id: int, limit: int = 10, offset: int = 0) -> list[Message]:
        return self.msg_repo.list_by_conversation(conversation_id, limit, offset)
    
    def delete_message(self, message_id: int, conversation_id: int) -> bool:
        # TODO - implement delete logic
        return self.msg_repo.delete_message(message_id, conversation_id)

    def send_message(self, conversation_id: int, user_text: str) -> Message:
        # 1. Save user message
        self.msg_repo.add_message(conversation_id, AuthorType.USER, user_text)

        # 2. Load conversation context
        messages = self.msg_repo.list_by_conversation(conversation_id)

        # 3. Ask the agent
        # agent_reply = self.agent.respond(messages)
        agent_reply = "This is a placeholder response from the agent."

        # 4. Save agent response
        msg = self.msg_repo.add_message(conversation_id, AuthorType.AGENT, agent_reply)

        return msg
