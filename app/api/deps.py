from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.user import User
from app.core.security import decode_token, is_expected_token_type

from app.services.conversation_service import ConversationService


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
    )

    try:
        payload = decode_token(token)
        if not is_expected_token_type(payload, "access"):
            raise credentials_exception

        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except Exception:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise credentials_exception

    return user


def verify_conversation_access(
    conversation_id: int,
    user = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    conversation_service = ConversationService(db)
    if not conversation_service.user_has_access_to_conversation(user.id, conversation_id):
        raise HTTPException(status_code=403, detail="Access to this conversation is forbidden")
    return True
