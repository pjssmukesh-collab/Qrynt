from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

UserRole = Literal["admin", "analyst", "viewer"]
PublicRegisterRole = Literal["analyst", "viewer"]


class UserRegisterRequest(BaseModel):
    """Payload to register a new user account (never allows self-assigning admin)."""

    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: PublicRegisterRole = "analyst"

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Please enter a valid email address.")
        return cleaned


class UserLoginRequest(BaseModel):
    """Payload to authenticate with email and password."""

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserResponse(BaseModel):
    """Safe user profile schema (never exposes hashed_password)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime


class AuthTokenResponse(BaseModel):
    """JWT access token response returned after login or registration."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class UserListResponse(BaseModel):
    """Admin-only list of registered users."""

    items: list[UserResponse]
    total: int


class AdminUserUpdateRequest(BaseModel):
    """Admin-only payload to update a user's role or active status."""

    role: UserRole | None = None
    is_active: bool | None = None
