"""
One-Time Password (OTP) generation and verification.

An OTP is the short numeric code sent by SMS that proves someone owns a
given phone number. We never store the code itself in the database or in
Redis in plain text - only a hash of it - so that even someone with direct
Redis access can't read active codes.

Codes are scoped by "purpose" (e.g. "login" vs "password_reset") so a code
requested for one flow can't be reused for the other, and they expire on
their own after `OTP_TTL_SECONDS`.
"""

import hashlib
import secrets

from app.core.redis_client import redis_client

OTP_TTL_SECONDS = 300  # 5 minutes
OTP_LENGTH = 5


def _otp_key(purpose: str, phone_number: str) -> str:
    return f"otp:{purpose}:{phone_number}"


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def generate_and_store_otp(purpose: str, phone_number: str) -> str:
    """Creates a new code, stores its hash in Redis with a TTL, and returns the plain code (to be sent by SMS)."""
    code = "".join(secrets.choice("0123456789") for _ in range(OTP_LENGTH))
    redis_client.set(_otp_key(purpose, phone_number), _hash_code(code), ex=OTP_TTL_SECONDS)
    return code


def verify_otp(purpose: str, phone_number: str, code: str) -> bool:
    """Checks the code against what's stored. Correct codes are single-use and deleted immediately after success."""
    key = _otp_key(purpose, phone_number)
    stored_hash = redis_client.get(key)
    if stored_hash is None:
        return False
    if not secrets.compare_digest(stored_hash, _hash_code(code)):
        return False
    redis_client.delete(key)
    return True
