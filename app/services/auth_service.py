from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.repositories.user_repository import UserRepository
from app.repositories.conversation_repository import ConversationRepository
from app.core.security import hash_password, verify_password
from app.models.user import User, UserRole
from app.core.exceptions import UserAlreadyExistsException


class AuthService:
    def __init__(self, db: Session):
        self.repository = UserRepository(db)

    def register_user(self, name: str, email: str, password: str, role: UserRole = UserRole.USER) -> User:
        if self.repository.get_user_by_email(email):
            raise UserAlreadyExistsException()

        user = self.repository.create_user(
            name=name,
            email=email,
            hashed_password=hash_password(password),
            role=role,
        )

        ConversationRepository(self.repository.db).get_or_create_by_user_id(user.id)
        return user

    def delete_user(self, user_id: int) -> bool:
        return self.repository.delete_user(user_id)

    def authenticate_user(self, email: str, password: str) -> User | None:
        user = self.repository.get_user_by_email(email)
        # patient accounts made by a caretaker have no password; they sign in with a join code
        if user and user.hashed_password and verify_password(password, user.hashed_password):
            return user
        return None

    def get_user(self, user_id: int) -> User | None:
        return self.repository.get_user_by_id(user_id)

    def update_profile(self, user: User, name: str) -> User:
        return self.repository.update_name(user, name.strip())

    def change_password(self, user: User, current_password: str, new_password: str) -> User:
        if not user.hashed_password or not verify_password(current_password, user.hashed_password):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        return self.repository.update_password(user, hash_password(new_password))
