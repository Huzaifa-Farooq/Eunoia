import enum

from sqlalchemy import Column, Integer, String, Enum
from app.db.base_class import Base


class UserRole(enum.Enum):
    USER = "user"            # uses Eunoia for themselves
    CARETAKER = "caretaker"  # looks after one or more patients
    PATIENT = "patient"      # account created and managed by a caretaker


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=True)
    role = Column(
        Enum(UserRole),
        nullable=False,
        default=UserRole.USER,
        server_default=UserRole.USER.name,
    )
