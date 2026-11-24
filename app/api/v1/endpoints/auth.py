from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.core.exceptions import UserAlreadyExistsException
from app.core.rate_limit import client_key, code_attempt_limiter
from app.db.session import get_db

from app.services.auth_service import AuthService
from app.services.care_service import PATIENT_EMAIL_DOMAIN, CareService
from app.models.user import UserRole
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    is_expected_token_type,
)
from app.schemas.auth import (
    ForgotPasswordRequest,
    JoinWithCodeRequest,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResendCodeRequest,
    ResetPasswordRequest,
    VerifyCodeRequest,
)
from app.core.security import hash_password
from app.models.email_code import EmailCodePurpose
from app.models.user import User
from app.services.email_code_service import EmailCodeService, pending_response, verification_enabled


router = APIRouter(prefix="/auth", tags=["auth"])


def _signed_in(user: User) -> dict:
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

    return _signed_in(user)


@router.post("/register")
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
    ):
    service = AuthService(db)
    if verification_enabled():
        existing = service.repository.get_user_by_email(data.email)
        if existing and not existing.email_verified:
            # never confirmed (e.g. a typo sign-up): whoever can read the inbox may take it over
            existing.name = data.name
            existing.hashed_password = hash_password(data.password)
            existing.role = UserRole(data.role)
            db.commit()
            return {"id": existing.id, "name": existing.name, "role": existing.role.value,
                    **pending_response(EmailCodeService(db).start(EmailCodePurpose.SIGNUP, existing.email, existing.id))}
    try:
        user = service.register_user(
            name=data.name,
            email=data.email,
            password=data.password,
            role=UserRole(data.role),
        )
    except UserAlreadyExistsException:
        raise HTTPException(status_code=400, detail="User already exists")

    if verification_enabled():
        return {"id": user.id, "name": user.name, "role": user.role.value,
                **pending_response(EmailCodeService(db).start(EmailCodePurpose.SIGNUP, user.email, user.id))}
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role.value}


@router.post("/verify-code")
def verify_code(
    data: VerifyCodeRequest,
    request: Request,
    db: Session = Depends(get_db),
    ):
    """Finishes sign up or login with the code from the email. Returns the sign-in tokens."""
    key = client_key(request)
    code_attempt_limiter.check(key)
    try:
        row = EmailCodeService(db).verify(
            data.verification_token, data.code, (EmailCodePurpose.SIGNUP, EmailCodePurpose.LOGIN)
        )
    except HTTPException as exc:
        if exc.status_code == 400:
            code_attempt_limiter.record_failure(key)
        raise
    user = db.get(User, row.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Account not found")
    if not user.email_verified:
        user.email_verified = True
        db.commit()
    return _signed_in(user)


@router.post("/resend-code")
def resend_code(data: ResendCodeRequest, db: Session = Depends(get_db)):
    """Emails a new code for the same sign up, login or patient account."""
    return pending_response(EmailCodeService(db).resend(data.verification_token))


@router.post("/forgot-password")
def forgot_password(data: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Step 1 of a password reset: emails a 6-digit code to the account's address."""
    email = data.email.strip()
    users = AuthService(db).repository
    user = users.get_user_by_email(email) or users.get_user_by_email(email.lower())
    # patients made without an email get a placeholder address that cannot receive mail
    if not user or user.email.endswith(f"@{PATIENT_EMAIL_DOMAIN}"):
        raise HTTPException(status_code=404, detail="No account found with this email.")
    codes = EmailCodeService(db)
    wait = codes.seconds_until_next(EmailCodePurpose.RESET, user.id)
    if wait:
        raise HTTPException(status_code=429, detail=f"Please wait {wait} seconds before asking for a new code.")
    return pending_response(codes.start(EmailCodePurpose.RESET, user.email, user.id))


@router.post("/reset-password")
def reset_password(
    data: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    ):
    """Step 2: checks the emailed code, saves the new password and signs the user in."""
    key = client_key(request)
    code_attempt_limiter.check(key)
    try:
        row = EmailCodeService(db).verify(data.verification_token, data.code, (EmailCodePurpose.RESET,))
    except HTTPException as exc:
        if exc.status_code == 400:
            code_attempt_limiter.record_failure(key)
        raise
    user = db.get(User, row.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Account not found")
    user.hashed_password = hash_password(data.new_password)
    user.email_verified = True  # the code proved they own the inbox
    db.commit()
    return _signed_in(user)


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
    return _signed_in(user)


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

