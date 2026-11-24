from pydantic import BaseModel, Field
from typing import Literal


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str
    # patients are created by a caretaker (see /care/patients/create), not here
    role: Literal["user", "caretaker"] = "user"


class JoinWithCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=6)


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class VerifyCodeRequest(BaseModel):
    verification_token: str = Field(min_length=10, max_length=100)
    code: str = Field(min_length=6, max_length=6)


class ResendCodeRequest(BaseModel):
    verification_token: str = Field(min_length=10, max_length=100)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class ResetPasswordRequest(BaseModel):
    verification_token: str = Field(min_length=10, max_length=100)
    code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=6)
