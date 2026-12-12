"""User authentication and profile schemas."""

from datetime import date, datetime
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator

AvatarChoice = Literal[
    "initial",
    "polaris",
    "saturn",
    "crescent",
    "constellation",
    "nebula",
    "telescope",
    "solar",
]


def _validate_birthday_value(v: Optional[date]) -> Optional[date]:
    if v is None:
        return None
    today = date.today()
    if v > today:
        raise ValueError("Birthday cannot be in the future.")
    age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
    if age < 5 or age > 120:
        raise ValueError("Birthday must correspond to an age between 5 and 120 years.")
    return v


def _validate_password_strength(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    if len(v) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not any(ch.isupper() for ch in v):
        raise ValueError("Password must include at least one uppercase letter.")
    if not any(ch.islower() for ch in v):
        raise ValueError("Password must include at least one lowercase letter.")
    if not any(ch.isdigit() for ch in v):
        raise ValueError("Password must include at least one number.")
    if not any(not ch.isalnum() for ch in v):
        raise ValueError("Password must include at least one special character.")
    return v


class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: Optional[str] = Field(default=None, max_length=128)
    birthday: Optional[date] = None
    age: Optional[int] = Field(default=None, ge=5, le=120)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        return _validate_password_strength(v) or v

    @field_validator("birthday")
    @classmethod
    def check_birthday(cls, v: Optional[date]) -> Optional[date]:
        return _validate_birthday_value(v)


class UserLoginRequest(BaseModel):
    username_or_email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("username_or_email")
    @classmethod
    def check_login_ident(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Please enter your username or email address.")
        if len(cleaned) < 3:
            raise ValueError("Username or email must be at least 3 characters long.")
        return cleaned

    @field_validator("password")
    @classmethod
    def check_login_password(cls, v: str) -> str:
        if not v:
            raise ValueError("Please enter your password.")
        return v


class UserProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=128)
    email: Optional[EmailStr] = None
    birthday: Optional[date] = None
    age: Optional[int] = Field(default=None, ge=5, le=120)
    avatar_id: Optional[AvatarChoice] = None
    current_password: Optional[str] = Field(default=None, max_length=128)
    new_password: Optional[str] = Field(default=None, min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_new_password_strength(cls, v: Optional[str]) -> Optional[str]:
        return _validate_password_strength(v)

    @field_validator("birthday")
    @classmethod
    def check_birthday(cls, v: Optional[date]) -> Optional[date]:
        return _validate_birthday_value(v)


class UserProfileResponse(BaseModel):
    id: int
    username: str
    email: str
    full_name: Optional[str] = None
    birthday: Optional[date] = None
    age: Optional[int] = None
    avatar_id: str = "initial"
    masked_password: str = "********"
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserProfileResponse


class ForgotPasswordRequest(BaseModel):
    username_or_email: str = Field(..., min_length=3, max_length=255)


class ResetPasswordRequest(BaseModel):
    username_or_email: str = Field(..., min_length=3, max_length=255)
    reset_code: str = Field(..., min_length=6, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_reset_password_strength(cls, v: str) -> str:
        return _validate_password_strength(v) or v
