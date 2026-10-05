"""Request/response shapes for the `users/me` (profile) endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from app.modules.users.models import UserRole


class UserMeOut(BaseModel):
    """What a logged-in user sees about their own account (`GET /users/me`)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    phone_number: str
    username: str | None
    national_id_or_reg: str | None
    full_name: str | None
    company_name: str | None
    email: str | None
    landline: str | None
    address: str | None
    profile_completed: bool
    role: UserRole
    # Only meaningful for `support_agent`/`dept_admin` - which department's
    # tickets this account is scoped to (spec §10). Exposed on `/users/me`
    # (not just `/admin/users`) so the frontend can drive its own staff-vs-
    # customer navigation/RBAC without a separate admin-only lookup.
    department_id: UUID | None
    organization_id: UUID | None
    is_active: bool
    has_password: bool
    # Promotional-broadcast opt-out (spec §8 "Admin broadcasts") - never
    # affects transactional/announcement sends. Toggle via
    # `PATCH /users/me/notification-preferences`.
    marketing_opt_in: bool
    created_at: datetime
    updated_at: datetime


class UserMeUpdate(BaseModel):
    """
    Fields a user is allowed to edit about themselves (`PATCH /users/me`).

    Deliberately excludes `role`, `is_active`, `organization_id`, and
    `phone_number` - those are either admin-only (role, is_active,
    organization_id per spec §10) or require a separate verification flow
    (changing phone number would need its own OTP step, not built yet).

    All fields are optional so a caller can send just the ones they want to
    change - anything left out (or sent as `null`) is left untouched.
    """

    full_name: str | None = None
    company_name: str | None = None
    email: str | None = None
    landline: str | None = None
    address: str | None = None
    national_id_or_reg: str | None = None
    username: str | None = None

    @field_validator(
    "full_name",
    "company_name",
    "national_id_or_reg",
    "username",
    "email",
    "landline",
    "address",
)
    @classmethod
    def blank_to_none(cls, v: str | None) -> str | None:
        """Treat an empty/whitespace-only string the same as "not provided"."""
        if v is not None and v.strip() == "":
            return None
        return v


class NotificationPreferencesUpdate(BaseModel):
    """Body for `PATCH /users/me/notification-preferences` - currently just the one toggle (spec §8: opt out of `promotional` broadcasts only; `transactional`/`announcement` are never gated by this)."""

    marketing_opt_in: bool


class SetPasswordIn(BaseModel):
    """
    Body for `POST /users/me/password`.

    - If the account doesn't have a password yet (signed up via OTP only),
      `current_password` is not required - just send `new_password`.
    - If the account already has a password, `current_password` must match
      it, or the request is rejected. This stops someone who only stole a
      short-lived access token (e.g. from a compromised device) from
      silently locking the real owner out by changing their password -
      they'd also need to already know the current one.
    """

    current_password: str | None = None
    new_password: str

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        return v


class MessageOut(BaseModel):
    message: str
