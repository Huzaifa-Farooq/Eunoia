from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.exceptions import UserAlreadyExistsException
from app.db.session import get_db
from sqlalchemy.orm import Session
from app.db.session import get_db

from app.services.auth_service import AuthService
from app.core.security import verify_password, create_access_token
from app.schemas.auth import LoginRequest, RegisterRequest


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
    # TODO: clear token etc
    return {"message": "Successfully logged out"}

