"""
SQLAlchemy model for the `users` table.

Fields follow spec §6 ("users"). A couple of pragmatic notes on where this
implementation is not a 100% literal copy of the spec table:

- `full_name` is nullable here, even though the spec doesn't mark it
  nullable. Reason: the spec's Auth endpoints (§7) don't include a separate
  "signup" endpoint, so `POST /auth/otp/verify` doubles as sign-up-on-first-use
  - a brand new user row is created the first time someone verifies an OTP
  for a phone number we haven't seen before, and at that point we only know
  their phone number. `full_name` gets filled in later via the `users`
  module's profile endpoints (not built yet).
- `organization_id` is a plain nullable UUID column with **no** foreign key
  constraint, because the `organizations` table (Phase 2) does not exist yet.
  This matches the project owner's explicit instruction to "skip
  organization_id logic for now, just leave the column."
- `department_id` is an addition beyond the spec's literal §6 column list -
  see its own comment below.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class UserRole(str, enum.Enum):
    """Roles from spec §10 (Roles & Permissions)."""

    customer = "customer"
    org_staff = "org_staff"
    org_approver = "org_approver"
    support_agent = "support_agent"
    dept_admin = "dept_admin"
    super_admin = "super_admin"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    phone_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    username: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    national_id_or_reg: Mapped[str | None] = mapped_column(String(50), nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    company_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    landline: Mapped[str | None] = mapped_column(String(30), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    profile_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, name="user_role", native_enum=True),
        nullable=False,
        default=UserRole.customer,
    )

    # Phase 2 field - see module docstring above.
    organization_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    # Not in the spec's original §6 "users" table - added so the admin
    # module's "assign agents [to departments]" behavior note (§8) has
    # something real to set. Only meaningful for `support_agent`/
    # `dept_admin` accounts; enforced in the admin router, not here.
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id"), nullable=True
    )

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Notification broadcast opt-out (spec §6 users, §8 "Admin broadcasts").
    # Only ever consulted for `notification_campaigns.category == "promotional"` -
    # transactional sends (OTP, payment, ticket updates) and `announcement`
    # broadcasts always bypass this, per that section's explicit rule.
    marketing_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    @property
    def has_password(self) -> bool:
        """Whether this account can log in via POST /auth/login (username+password), not just OTP."""
        return self.password_hash is not None
