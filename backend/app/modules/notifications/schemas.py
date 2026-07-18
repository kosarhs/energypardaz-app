"""Request/response shapes for the `notifications` module (personal feed + admin campaigns)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.notifications.models import (
    CampaignCategory,
    CampaignStatus,
    CampaignTargetType,
    NotificationChannel,
)


class NotificationCampaignSummaryOut(BaseModel):
    """
    Just enough of the parent campaign for the frontend notification
    dropdown to render a rich card and know whether its CTA is still live
    - spec's frontend ask: "different icon/color accent" per `category`,
    banner + CTA when `image_url`/`cta_label`/`cta_link` are set, and a
    greyed-out/disabled CTA once `is_expired`. Deliberately NOT the full
    `NotificationCampaignOut` (no stats, no `target_*`, no `status`) -
    a customer has no business seeing who else a broadcast targeted.
    """

    id: UUID
    category: CampaignCategory
    image_url: str | None
    cta_label: str | None
    cta_link: str | None
    is_expired: bool


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    channel: NotificationChannel
    template_key: str
    payload: dict[str, Any]
    status: str
    sent_at: datetime | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime
    # `None` for every automatic/system notification - only set on rows
    # fanned out from an admin campaign (spec §8 "Admin broadcasts").
    campaign_id: UUID | None
    # `None` unless `campaign_id` is set - see `NotificationCampaignSummaryOut`.
    campaign: NotificationCampaignSummaryOut | None = None


# ---------------------------------------------------------------------------
# Admin - notification campaigns (broadcasts), spec §6/§7/§8.
# ---------------------------------------------------------------------------

_ALLOWED_CHANNEL_VALUES = {"in_app", "push", "sms"}


class NotificationCampaignCreateIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)
    category: CampaignCategory
    image_url: str | None = None
    cta_label: str | None = Field(default=None, max_length=100)
    cta_link: str | None = Field(default=None, max_length=300)
    channels: list[str] = Field(min_length=1, description="Any of: in_app, push, sms.")
    target_type: CampaignTargetType
    # Role name for `by_role`, user id for `single_user`, omitted/null for `all_users`.
    target_value: str | None = None
    scheduled_at: datetime | None = Field(default=None, description="Omit/null to send immediately on /send.")
    expires_at: datetime | None = Field(default=None, description="After this, the CTA is treated as expired.")

    @field_validator("channels")
    @classmethod
    def _validate_channels(cls, v: list[str]) -> list[str]:
        unknown = set(v) - _ALLOWED_CHANNEL_VALUES
        if unknown:
            raise ValueError(f"Unknown channel(s): {sorted(unknown)}. Allowed: {sorted(_ALLOWED_CHANNEL_VALUES)}.")
        # De-dupe while preserving order - sending the same channel twice
        # per recipient would just be a duplicate notification.
        seen: list[str] = []
        for channel in v:
            if channel not in seen:
                seen.append(channel)
        return seen


class NotificationCampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    body: str
    category: CampaignCategory
    image_url: str | None
    cta_label: str | None
    cta_link: str | None
    channels: list[str]
    target_type: CampaignTargetType
    target_value: str | None
    scheduled_at: datetime | None
    status: CampaignStatus
    expires_at: datetime | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    sent_at: datetime | None
    # Computed at read time (not stored) - see campaign_service.is_campaign_expired.
    is_expired: bool


class NotificationCampaignStatsOut(NotificationCampaignOut):
    """`NotificationCampaignOut` plus the basic stats spec §7 asks the list/detail endpoints to include."""

    recipient_count: int
    delivered_count: int
    read_count: int


class CampaignImageUploadOut(BaseModel):
    """`POST /admin/notifications/campaigns/upload-image` - an absolute URL, ready to use directly as `image_url` on `NotificationCampaignCreateIn`."""

    url: str


class NotificationCampaignPreviewOut(BaseModel):
    """`POST /admin/notifications/campaigns/{id}/preview` - exactly what would be sent, nothing persisted or delivered."""

    title: str
    body: str
    image_url: str | None
    cta_label: str | None
    cta_link: str | None
    cta_expired: bool
    channels: list[str]
    category: CampaignCategory
    estimated_recipient_count: int
