from sqlalchemy.orm import Session
from app.repositories.user_repository import UserRepository
from app.repositories.conversation_repository import ConversationRepository
from app.core.security import hash_password, verify_password
from app.models.user import User
from app.core.exceptions import UserAlreadyExistsException


class AuthService:
    def __init__(self, db: Session):
        self.repository = UserRepository(db)

    def register_user(self, name: str, email: str, password: str) -> User:
        if self.repository.get_user_by_email(email):
            raise UserAlreadyExistsException()

        user = self.repository.create_user(
            name=name,
            email=email,
            hashed_password=hash_password(password),
        )

        ConversationRepository(self.repository.db).get_or_create_by_user_id(user.id)
        return user

    def delete_user(self, user_id: int) -> bool:
        return self.repository.delete_user(user_id)
    
    def authenticate_user(self, email: str, password: str) -> User | None:
        user = self.repository.get_user_by_email(email)
        if user and verify_password(password, user.hashed_password):
            return user
        return None
