"""Pydantic schemas for role-based authentication, registration, and session inspection."""

import re
import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.security import Role

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(v: str) -> str:
    cleaned = v.strip().lower()
    if len(cleaned) > 255 or not _EMAIL_RE.match(cleaned):
        raise ValueError("Please enter a valid email address.")
    return cleaned


class PatientRegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=120)

    @field_validator("email")
    @classmethod
    def _valid_email(cls, v: str) -> str:
        return _normalize_email(v)

    @field_validator("display_name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Display name cannot be blank.")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    expected_role: Literal["patient", "physiotherapist"] | None = None

    @field_validator("email")
    @classmethod
    def _valid_email(cls, v: str) -> str:
        return _normalize_email(v)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    role: Literal["patient", "physiotherapist"] = "patient"

    @field_validator("email")
    @classmethod
    def _valid_email(cls, v: str) -> str:
        return _normalize_email(v)


class ForgotPasswordResponse(BaseModel):
    status: str = "accepted"
    message: str
    development_note: str | None = None


class AuthUserRead(BaseModel):
    user_id: uuid.UUID | None
    email: str | None
    role: Role
    actor_id: uuid.UUID | None
    display_name: str


class AuthSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user: AuthUserRead


class TokenRequest(BaseModel):
    role: Role
    actor_id: uuid.UUID | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Role
    actor_id: uuid.UUID | None
    expires_in_seconds: int


class PrincipalRead(BaseModel):
    role: Role
    actor_id: uuid.UUID | None
    user_id: uuid.UUID | None = None
    email: str | None = None
    display_name: str | None = None
    subject: str
    auth_enforced: bool


class LogoutResponse(BaseModel):
    status: str = "logged_out"
    detail: str = "Session token has been revoked."
