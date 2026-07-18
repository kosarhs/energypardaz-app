"""
SQLAlchemy models for the `notifications` and `notification_campaigns`
tables - spec §6 ("notifications" / "notification_campaigns") and §8
("SMS: OTP, payment confirmation, due-date reminder, ticket status
change" / "Notification center with 'mark as read'" / "Admin
broadcasts").

`Notification` rows are created two ways:
- Automatically, as a side effect of something else happening (an OTP
  sent, a payment succeeding, a ticket's status changing) - one row,
  `campaign_id` always `None`. See `service.py`'s `send_notification()`.
- Fanned out from a `NotificationCampaign` an admin sends - one row PER
  recipient PER channel, `campaign_id` set so campaign stats (recipient/
  delivered/read counts) can be computed by counting these rows.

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

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base


class NotificationChannel(str, enum.Enum):
    sms = "sms"
    push = "push"
    email = "email"
    in_app = "in_app"


class CampaignCategory(str, enum.Enum):
    """
    Drives the opt-out rule (spec §8 "Admin broadcasts"): `marketing_opt_in`
    is only ever consulted for `promotional`. `transactional` and
    `announcement` always reach every targeted recipient.
    """

    transactional = "transactional"
    promotional = "promotional"
    announcement = "announcement"


class CampaignChannel(str, enum.Enum):
    """Deliberately a subset of `NotificationChannel` - `email` isn't offered as a campaign channel yet (no real sender exists for it at all)."""

    in_app = "in_app"
    push = "push"
    sms = "sms"


class CampaignTargetType(str, enum.Enum):
    all_users = "all_users"
    by_role = "by_role"
    single_user = "single_user"


class CampaignStatus(str, enum.Enum):
    draft = "draft"
    scheduled = "scheduled"
    sending = "sending"
    sent = "sent"
    failed = "failed"


class NotificationCampaign(Base):
    __tablename__ = "notification_campaigns"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[CampaignCategory] = mapped_column(
        SAEnum(CampaignCategory, name="campaign_category", native_enum=True), nullable=False
    )
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    cta_label: Mapped[str | None] = mapped_column(String(100), nullable=True)
    cta_link: Mapped[str | None] = mapped_column(String(300), nullable=True)

    # Stored as a plain string array (not `ARRAY(SAEnum)`) to keep the
    # migration simple - validated against `CampaignChannel` in schemas.py.
    channels: Mapped[list[str]] = mapped_column(ARRAY(String(20)), nullable=False)

    target_type: Mapped[CampaignTargetType] = mapped_column(
        SAEnum(CampaignTargetType, name="campaign_target_type", native_enum=True), nullable=False
    )
    # Role name (for `by_role`) or user id (for `single_user`); unused/`None` for `all_users`.
    target_value: Mapped[str | None] = mapped_column(String(100), nullable=True)

    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[CampaignStatus] = mapped_column(
        SAEnum(CampaignStatus, name="campaign_status", native_enum=True),
        nullable=False,
        default=CampaignStatus.draft,
    )
    # After this, a promotional CTA is treated as expired - see `is_expired` in schemas.py.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    # Stamped once the fan-out actually runs (immediately, or when the beat task picks up a due schedule).
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)

    channel: Mapped[NotificationChannel] = mapped_column(
        SAEnum(NotificationChannel, name="notification_channel", native_enum=True), nullable=False
    )
    # e.g. "otp_login", "otp_password_reset", "wallet_deposit_success",
    # "order_payment_success", "wallet_withdrawal_approved",
    # "ticket_status_changed", "campaign" - identifies which event
    # produced this row. Spec §8 mentions admin-editable "notification
    # templates" keyed by event type; that admin UI isn't built yet, so
    # for now this is just a stable lookup key baked into the message
    # text at send time.
    template_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # Plain string per spec (not a DB enum) - this module only ever writes
    # "pending" -> "sent" / "failed".
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Set only when this row was fanned out from an admin broadcast (spec
    # §8 "Admin broadcasts") - `None` for every automatic system send.
    # Lets `GET /admin/notifications/campaigns/{id}` compute
    # recipient/delivered/read counts by counting rows with this set,
    # and lets the frontend show "why did I get this" / apply the
    # campaign's CTA-expiry state to an individual notification.
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("notification_campaigns.id"), nullable=True, index=True
    )
    # `lazy="joined"` (not the default lazy-load) - `GET /notifications`
    # (router.py) needs the campaign's category/image/CTA/expiry on every
    # row to render a rich card (frontend), so every listing query already
    # LEFT JOINs this in one round trip instead of N+1 lazy loads.
    campaign: Mapped["NotificationCampaign | None"] = relationship(lazy="joined")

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
