"""
Auth endpoints - spec §7 ("Auth") and behavior notes in §8.

Two ways to log in, per spec §3:
1. SMS OTP: `POST /auth/otp/request` (get a code by SMS) then
   `POST /auth/otp/verify` (prove you got it, receive tokens). If this is
   the first time we've seen this phone number, an account is created
   automatically - there's no separate "sign up" endpoint in the spec, so
   OTP verification doubles as sign-up-on-first-use.
2. Username + password: `POST /auth/login`.

Both paths return the same shape: an access token (short-lived) and a
refresh token (long-lived) - see `app/core/security.py` for what those mean.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from jwt import PyJWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rate_limit import rate_limiter
from app.core.security import (
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.modules.auth.otp import OTP_TTL_SECONDS, generate_and_store_otp, verify_otp
from app.modules.auth.schemas import (
    LoginIn,
    LogoutIn,
    MessageOut,
    OTPRequestIn,
    OTPVerifyIn,
    PasswordForgotIn,
    PasswordResetIn,
    RefreshIn,
    TokenOut,
)
from app.modules.auth.sms_templates import build_otp_login_message
from app.modules.auth.token_denylist import is_token_revoked, revoke_token
from app.modules.integrations.sms_provider import get_sms_provider
from app.modules.integrations.sms_provider.kavenegar import SmsSendError
from app.modules.notifications.models import NotificationChannel
from app.modules.notifications.service import send_notification
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/auth", tags=["auth"])

# Rate limits per spec §8 ("OTP requests are rate-limited per phone number
# and per IP") plus the project's non-negotiable rule to also rate-limit
# login attempts.
_otp_phone_limiter = rate_limiter("otp_request_phone", max_requests=3, window_seconds=600)
_otp_ip_limiter = rate_limiter("otp_request_ip", max_requests=10, window_seconds=600)
_login_username_limiter = rate_limiter("login_username", max_requests=5, window_seconds=900)
_login_ip_limiter = rate_limiter("login_ip", max_requests=20, window_seconds=900)

# SECURITY: verify_otp() itself has no attempt limit (see otp.py) - a 5-digit
# code is only 100,000 possibilities, so WITHOUT a limiter here, an attacker
# who knows a victim's phone number could brute-force it within its
# OTP_TTL_SECONDS lifetime by hammering /otp/verify or /password/reset with
# no rate limiting at all (found during a security review). Limited tighter
# and to the code's own lifetime, since after that the code is dead anyway.
_otp_verify_phone_limiter = rate_limiter("otp_verify_phone", max_requests=7, window_seconds=OTP_TTL_SECONDS)
_otp_verify_ip_limiter = rate_limiter("otp_verify_ip", max_requests=30, window_seconds=OTP_TTL_SECONDS)
_password_reset_verify_phone_limiter = rate_limiter(
    "password_reset_verify_phone", max_requests=7, window_seconds=OTP_TTL_SECONDS
)
_password_reset_verify_ip_limiter = rate_limiter(
    "password_reset_verify_ip", max_requests=30, window_seconds=OTP_TTL_SECONDS
)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _issue_tokens(user: User) -> TokenOut:
    return TokenOut(
        access_token=create_access_token(str(user.id), user.role.value),
        refresh_token=create_refresh_token(str(user.id), user.role.value),
    )


@router.post("/otp/request", response_model=MessageOut)
def request_otp(payload: OTPRequestIn, request: Request, db: Session = Depends(get_db)) -> MessageOut:
    _otp_phone_limiter(payload.phone_number)
    _otp_ip_limiter(_client_ip(request))

    code = generate_and_store_otp("login", payload.phone_number)
    message = build_otp_login_message(code)

    # A brand-new phone number has no `users` row yet (accounts are
    # created on first OTP *verify*, not on request - see verify_otp_code
    # below), so there's no user_id to attach a notifications row to in
    # that case; the SMS itself still goes out either way, it just isn't
    # logged in the notification center until the account exists.
    existing_user = db.scalar(select(User).where(User.phone_number == payload.phone_number))
    if existing_user is not None:
        send_notification(
            db,
            user=existing_user,
            channel=NotificationChannel.sms,
            template_key="otp_login",
            message=message,
        )
    else:
        try:
            get_sms_provider().send_sms(payload.phone_number, message)
        except SmsSendError:
            # The provider already logged the specific reason (invalid
            # number, insufficient credit, network error, ...) - the caller
            # only ever sees one generic message, both to avoid leaking
            # provider/business details and because there's nothing they
            # can do about most of these reasons anyway.
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to send verification code. Please try again in a moment.",
            )

    return MessageOut(message="A verification code has been sent to your phone number.")


@router.post("/otp/verify", response_model=TokenOut)
def verify_otp_code(payload: OTPVerifyIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    _otp_verify_phone_limiter(payload.phone_number)
    _otp_verify_ip_limiter(_client_ip(request))

    if not verify_otp("login", payload.phone_number, payload.code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification code.")

    user = db.scalar(select(User).where(User.phone_number == payload.phone_number))
    if user is None:
        # First time we've seen this phone number - create the account now.
        user = User(
    phone_number=payload.phone_number,
    role=UserRole.customer,
    profile_completed=False,
)
        db.add(user)
        db.commit()
        db.refresh(user)
    elif not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account has been deactivated.")

    return _issue_tokens(user)


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    _login_username_limiter(payload.username)
    _login_ip_limiter(_client_ip(request))

    user = db.scalar(select(User).where(User.username == payload.username))
    if user is None or user.password_hash is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account has been deactivated.")

    return _issue_tokens(user)


@router.post("/refresh", response_model=TokenOut)
def refresh(payload: RefreshIn, db: Session = Depends(get_db)) -> TokenOut:
    try:
        token_data = decode_token(payload.refresh_token)
    except PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token.")

    if token_data.get("type") != TokenType.refresh.value:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type.")
    if is_token_revoked(token_data["jti"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="This refresh token has been revoked.")

    try:
        user = db.get(User, uuid.UUID(token_data["sub"]))
    except (ValueError, TypeError):
        user = None
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive.")

    # Rotation: the old refresh token can never be used again, even if it
    # leaks later.
    revoke_token(token_data["jti"], token_data["exp"])

    return _issue_tokens(user)


@router.post("/logout", response_model=MessageOut)
def logout(payload: LogoutIn) -> MessageOut:
    try:
        token_data = decode_token(payload.refresh_token)
    except PyJWTError:
        # Already invalid/expired - nothing left to revoke, but logout
        # should still appear to succeed from the caller's point of view.
        return MessageOut(message="Logged out.")

    if token_data.get("type") == TokenType.refresh.value:
        revoke_token(token_data["jti"], token_data["exp"])

    return MessageOut(message="Logged out.")


@router.post("/password/forgot", response_model=MessageOut)
def password_forgot(payload: PasswordForgotIn, request: Request, db: Session = Depends(get_db)) -> MessageOut:
    _otp_phone_limiter(payload.phone_number)
    _otp_ip_limiter(_client_ip(request))

    user = db.scalar(select(User).where(User.phone_number == payload.phone_number))
    if user is not None and user.is_active:
        code = generate_and_store_otp("password_reset", payload.phone_number)
        send_notification(
            db,
            user=user,
            channel=NotificationChannel.sms,
            template_key="otp_password_reset",
            message=f"Your Electricity Platform password reset code is: {code}",
        )

    # Same response whether or not the phone number is registered, so this
    # endpoint can't be used to check which phone numbers have accounts.
    return MessageOut(message="If this phone number is registered, a reset code has been sent.")


@router.post("/password/reset", response_model=MessageOut)
def password_reset(payload: PasswordResetIn, request: Request, db: Session = Depends(get_db)) -> MessageOut:
    _password_reset_verify_phone_limiter(payload.phone_number)
    _password_reset_verify_ip_limiter(_client_ip(request))

    if not verify_otp("password_reset", payload.phone_number, payload.code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset code.")

    user = db.scalar(select(User).where(User.phone_number == payload.phone_number))
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset code.")

    user.password_hash = hash_password(payload.new_password)
    db.commit()

    return MessageOut(message="Password has been reset successfully.")
