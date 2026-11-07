from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.core.exceptions import UserAlreadyExistsException
from app.core.rate_limit import client_key, code_attempt_limiter
from app.db.session import get_db

from app.services.auth_service import AuthService
from app.services.care_service import CareService
from app.models.user import UserRole
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    is_expected_token_type,
)
from app.schemas.auth import LoginRequest, RegisterRequest, RefreshTokenRequest, JoinWithCodeRequest


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(
    data: LoginRequest,
    db: Session = Depends(get_db),
    ):
    service = AuthService(db)
    user = service.authenticate_user(
        email=data.email,
        password=data.password,
    )
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token_data = {"sub": str(user.id)}
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role.value,
        "access_token": create_access_token(token_data),
        "refresh_token": create_refresh_token(token_data),
        "token_type": "bearer",
    }


@router.post("/register")
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
    ):
    service = AuthService(db)
    try:
        user = service.register_user(
            name=data.name,
            email=data.email,
            password=data.password,
            role=UserRole(data.role),
        )
    except UserAlreadyExistsException:
        raise HTTPException(status_code=400, detail="User already exists")

    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role.value}


@router.post("/join")
def join_with_code(
    data: JoinWithCodeRequest,
    request: Request,
    db: Session = Depends(get_db),
    ):
    """Signs in a patient's phone with the 6-digit code from their caretaker."""
    key = client_key(request)
    code_attempt_limiter.check(key)
    try:
        user = CareService(db).join_with_code(data.code)
    except HTTPException as exc:
        if exc.status_code == 400:  # wrong or expired code
            code_attempt_limiter.record_failure(key)
        raise

    token_data = {"sub": str(user.id)}
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role.value,
        "access_token": create_access_token(token_data),
        "refresh_token": create_refresh_token(token_data),
        "token_type": "bearer",
    }


@router.post("/logout")
def logout():
    # Stateless JWT logout is handled client-side by discarding tokens.
    return {"message": "Successfully logged out"}


@router.post("/refresh")
def refresh_token(data: RefreshTokenRequest):
    try:
        payload = decode_token(data.refresh_token)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    if not is_expected_token_type(payload, "refresh"):
        raise HTTPException(status_code=401, detail="Invalid refresh token type")

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    token_data = {"sub": user_id}
    return {
        "access_token": create_access_token(token_data),
        "refresh_token": create_refresh_token(token_data),
        "token_type": "bearer",
    }

