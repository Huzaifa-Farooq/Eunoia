from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.exceptions import UserAlreadyExistsException
from app.db.session import get_db
from jose import jwt
from pydantic import BaseModel
from app.services.auth_service import AuthService
from sqlalchemy.orm import Session
from app.db.session import get_db

from app.core.security import verify_password, create_access_token

router = APIRouter(prefix="/auth", tags=["auth"])

class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str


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

    token = create_access_token({
        "sub": str(user.id)
    })
    return {"access_token": token, "token_type": "bearer"}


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
        )
    except UserAlreadyExistsException:
        raise HTTPException(status_code=400, detail="User already exists")

    return {"id": user.id, "name": user.name, "email": user.email}


@router.post("/logout")
def logout():
    # In a real application, you might want to handle token blacklisting here
    return {"message": "Successfully logged out"}

