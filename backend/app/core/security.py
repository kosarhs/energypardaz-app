"""
Password hashing and JWT (JSON Web Token) helpers.

A JWT is a signed piece of text that proves who a user is without the
server needing to remember anything about their session - this is what
keeps the backend "stateless" per spec §4.1 (any backend container can
verify any token, since the signing secret is shared, not stored in one
instance's memory).

We issue two kinds of tokens per spec §3/§7:
- an **access token** (short-lived, e.g. 15 minutes) sent with every
  authenticated API request
- a **refresh token** (long-lived, e.g. 30 days) used only to get a new
  access token once the old one expires, via `POST /auth/refresh`

Passwords are hashed with Argon2 (spec §3/§8) - never stored in plain text.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum

import jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")

JWT_ALGORITHM = "HS256"

# The literal default below (also visible in .env.example) is INTENTIONALLY
# a known, public placeholder - never a real secret - so it can be checked
# against here.
_DEFAULT_JWT_SECRET = "change-me"
_MIN_JWT_SECRET_LENGTH = 32


class JwtConfigError(RuntimeError):
    """Raised when JWT_SECRET is missing/still the placeholder/too short - see validate_jwt_secret_config()."""


def validate_jwt_secret_config() -> None:
    """
    SECURITY: fail-fast startup check (called from main.py/celery_app.py,
    same pattern as the SMS/payment-gateway config checks) - found during a
    security review that NOTHING previously stopped the app from silently
    signing every JWT with the hardcoded, publicly-known default
    "change-me" if `.env` ever omitted `JWT_SECRET`. Since that string is
    now public (it's right here in the source), anyone could forge a valid
    token for ANY user, including super_admin, if this were ever missed in
    a real deployment.
    """
    secret = settings.JWT_SECRET
    if settings.ENV == "production":
        if not secret or secret == _DEFAULT_JWT_SECRET or len(secret) < _MIN_JWT_SECRET_LENGTH:
            raise JwtConfigError(
                "JWT_SECRET must be set in .env to a random string of at least "
                f"{_MIN_JWT_SECRET_LENGTH} characters before running in production - "
                "the default placeholder value is public and must never be used for real tokens."
            )
    elif secret == _DEFAULT_JWT_SECRET:
        logging.getLogger("security").warning(
            "JWT_SECRET is still the default placeholder value - fine for local development, "
            "but this MUST be changed to a real random secret before any production deployment."
        )


class TokenType(str, Enum):
    access = "access"
    refresh = "refresh"


def hash_password(plain_password: str) -> str:
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    return pwd_context.verify(plain_password, password_hash)


def _create_token(user_id: str, role: str, token_type: TokenType, expires_delta: timedelta) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "role": role,
        "type": token_type.value,
        "jti": str(uuid.uuid4()),  # unique token ID, used to revoke this specific token on logout
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=JWT_ALGORITHM)


def create_access_token(user_id: str, role: str) -> str:
    return _create_token(user_id, role, TokenType.access, timedelta(minutes=settings.JWT_ACCESS_TTL_MIN))


def create_refresh_token(user_id: str, role: str) -> str:
    return _create_token(user_id, role, TokenType.refresh, timedelta(days=settings.JWT_REFRESH_TTL_DAYS))


def decode_token(token: str) -> dict:
    """Raises `jwt.PyJWTError` (or a subclass) if the token is invalid, tampered with, or expired."""
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[JWT_ALGORITHM])
