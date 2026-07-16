"""
SQLAlchemy model for the `notifications` table - spec §6 ("notifications")
and §8 ("SMS: OTP, payment confirmation, due-date reminder, ticket status
change" / "Notification center with 'mark as read'").

`channel` has all four values from the spec's enum, but only `sms` is
actually wired up to a real send right now, reusing the same
`integrations/sms_provider` (mock, for now) the auth module already uses
for OTP codes - `push`/`email` exist for forward-compatibility but nothing
sends through them yet (spec §9/§13: push via PWA service worker and
email receipts are later work). `in_app` needs no delivery step at all -
the row simply existing here, visible through `GET /notifications`, IS
the in-app notification.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class NotificationChannel(str, enum.Enum):
    sms = "sms"
    push = "push"
    email = "email"
    in_app = "in_app"


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)

    channel: Mapped[NotificationChannel] = mapped_column(
        SAEnum(NotificationChannel, name="notification_channel", native_enum=True), nullable=False
    )
    # e.g. "otp_login", "otp_password_reset", "wallet_deposit_success",
    # "order_payment_success", "wallet_withdrawal_approved",
    # "ticket_status_changed" - identifies which event produced this row.
    # Spec §8 mentions admin-editable "notification templates" keyed by
    # event type; that admin UI isn't built yet, so for now this is just a
    # stable lookup key baked into the message text at send time.
    template_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # Plain string per spec (not a DB enum) - this module only ever writes
    # "pending" -> "sent" / "failed".
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Both below are additions beyond the spec's literal §6 column list:
    # - `is_read`/`read_at`: nothing in the spec's own columns can record
    #   "mark as read" (§8), which `PATCH /notifications/{id}/read` needs
    #   somewhere real to write to.
    # - `created_at`: `sent_at` is nullable (a notification could exist in
    #   `pending` with no send time yet), so it's not a safe sort/filter
    #   column on its own; `created_at` always has a value.
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
