"""Request/response schemas (shapes of the JSON going in and out) for the auth endpoints."""

import re

from pydantic import BaseModel, field_validator

PHONE_REGEX = re.compile(r"^\+?[0-9]{10,15}$")


def _validate_phone(v: str) -> str:
    if not PHONE_REGEX.match(v):
        raise ValueError("Phone number must be 10-15 digits, optionally starting with +")
    return v


class OTPRequestIn(BaseModel):
    phone_number: str

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return _validate_phone(v)


class OTPVerifyIn(BaseModel):
    phone_number: str
    code: str


class LoginIn(BaseModel):
    username: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshIn(BaseModel):
    refresh_token: str


class LogoutIn(BaseModel):
    refresh_token: str


class PasswordForgotIn(BaseModel):
    phone_number: str

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return _validate_phone(v)


class PasswordResetIn(BaseModel):
    phone_number: str
    code: str
    new_password: str

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return _validate_phone(v)

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        return v


class MessageOut(BaseModel):
    message: str
