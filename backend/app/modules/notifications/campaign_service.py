"""
Business logic for admin-initiated notification campaigns (broadcasts) -
spec §6 ("notification_campaigns") and §8 ("Admin broadcasts").

Kept separate from `service.py` (which owns the automatic, single-user,
side-effect notifications every other module triggers) because campaigns
have a fundamentally different shape: one admin action can fan out to
thousands of `notifications` rows, must never block the request that
triggered it, and carries its own targeting/opt-out/expiry rules that
don't apply to a transactional send.

Functions here are plain, synchronous, DB-session-taking functions -
`admin_router.py` calls them directly for read-only work (preview,
recipient count), and the Celery task wrapper (`tasks.py`) calls
`send_campaign_now()` from inside a worker process for the real fan-out.
Keeping the actual sending logic here (not inline in the Celery task)
means it's just as easy to unit-test synchronously as it is to run for
real under Celery.
"""

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.notifications.models import (
    CampaignCategory,
    CampaignStatus,
    CampaignTargetType,
    Notification,
    NotificationCampaign,
    NotificationChannel,
)
from app.modules.notifications.service import send_notification
from app.modules.users.models import User, UserRole

logger = logging.getLogger("notifications.campaigns")


class CampaignNotFoundError(Exception):
    pass


def is_campaign_expired(campaign: NotificationCampaign, *, now: datetime | None = None) -> bool:
    """Whether this campaign's CTA should be treated as expired - spec §8: 'the CTA button should be treated as expired'. `None` `expires_at` never expires."""
    if campaign.expires_at is None:
        return False
    now = now or datetime.now(timezone.utc)
    return campaign.expires_at <= now


def resolve_recipients(db: Session, campaign: NotificationCampaign) -> list[User]:
    """
    Resolves `target_type`/`target_value` into the actual list of users to
    notify, AT CALL TIME (not at campaign-creation time) - spec §8: "so a
    scheduled campaign always reaches whoever matches at the moment it
    actually goes out." Always excludes inactive (suspended) accounts;
    for `promotional` campaigns also excludes anyone with
    `marketing_opt_in=False` - never applied to `transactional`/
    `announcement` (spec §8's explicit opt-out rule).
    """
    stmt = select(User).where(User.is_active.is_(True))

    if campaign.target_type == CampaignTargetType.all_users:
        pass
    elif campaign.target_type == CampaignTargetType.by_role:
        stmt = stmt.where(User.role == UserRole(campaign.target_value))
    elif campaign.target_type == CampaignTargetType.single_user:
        stmt = stmt.where(User.id == uuid.UUID(campaign.target_value))
    else:  # pragma: no cover - exhaustive over the enum
        raise ValueError(f"Unknown target_type: {campaign.target_type}")

    if campaign.category == CampaignCategory.promotional:
        stmt = stmt.where(User.marketing_opt_in.is_(True))

    return list(db.scalars(stmt))


def render_preview(db: Session, campaign: NotificationCampaign) -> dict:
    """Exactly what `POST /admin/notifications/campaigns/{id}/send` would send, without sending or persisting anything - spec §7."""
    recipients = resolve_recipients(db, campaign)
    return {
        "title": campaign.title,
        "body": campaign.body,
        "image_url": campaign.image_url,
        "cta_label": campaign.cta_label,
        "cta_link": campaign.cta_link,
        "cta_expired": is_campaign_expired(campaign),
        "channels": list(campaign.channels),
        "category": campaign.category,
        "estimated_recipient_count": len(recipients),
    }


def campaign_stats(db: Session, campaign_id: uuid.UUID) -> dict:
    """Recipient/delivered/read counts for `GET /admin/notifications/campaigns[/{id}]` - computed by counting fanned-out `notifications` rows, never a separately-persisted counter that could drift."""
    rows = list(db.scalars(select(Notification).where(Notification.campaign_id == campaign_id)))
    return {
        "recipient_count": len(rows),
        "delivered_count": sum(1 for r in rows if r.status == "sent"),
        "read_count": sum(1 for r in rows if r.is_read),
    }


def send_campaign_now(db: Session, campaign_id: uuid.UUID) -> None:
    """
    Performs the actual fan-out: one `notifications` row (+ real delivery
    for `sms`) per targeted recipient per selected channel. Meant to be
    called from inside a Celery task (`tasks.py`), never directly from a
    request handler - the caller is responsible for opening/closing the
    `Session` (a fresh one per task run, since this runs in a separate
    worker process from the request that triggered it).

    Defensive by design, same spirit as `send_notification()`: a single
    recipient failing to send must not abort the whole campaign. Only a
    failure to even START the run (e.g. campaign vanished) marks the
    campaign `failed`.
    """
    campaign = db.get(NotificationCampaign, campaign_id)
    if campaign is None:
        raise CampaignNotFoundError(f"Campaign {campaign_id} not found.")

    try:
        recipients = resolve_recipients(db, campaign)
        message = campaign.body
        for user in recipients:
            for channel_value in campaign.channels:
                send_notification(
                    db,
                    user=user,
                    channel=NotificationChannel(channel_value),
                    template_key="campaign",
                    message=message,
                    payload={
                        "campaign_id": str(campaign.id),
                        "title": campaign.title,
                        "body": campaign.body,
                        "cta_label": campaign.cta_label,
                        "cta_link": campaign.cta_link,
                    },
                    campaign_id=campaign.id,
                )

        campaign.status = CampaignStatus.sent
        campaign.sent_at = datetime.now(timezone.utc)
        db.commit()
    except Exception:
        logger.exception("Campaign %s failed to send", campaign_id)
        db.rollback()
        campaign = db.get(NotificationCampaign, campaign_id)
        if campaign is not None:
            campaign.status = CampaignStatus.failed
            db.commit()
        raise


def dispatch_due_scheduled_campaigns(db: Session) -> list[uuid.UUID]:
    """
    Called by the Celery beat periodic task (spec §8: "a periodic Celery
    beat task that checks for due campaigns"). Finds every `scheduled`
    campaign whose `scheduled_at` has passed, immediately flips each to
    `sending` (committed before returning), and hands each one off as
    its own `send_campaign_task` - kept as a separate fan-out-of-tasks
    step (rather than sending inline here) so one huge campaign can't
    make every other due campaign wait behind it, and so this function
    stays trivially unit-testable without touching Celery at all.

    Flipping status to `sending` here (not inside `send_campaign_now`) is
    what makes this safe to call from every beat tick without double-
    sending a campaign that's still mid-flight from a previous tick -
    once no longer `scheduled`, this query can never pick it up again.
    Returns the ids it found, so the caller (the Celery task) can enqueue
    them.
    """
    now = datetime.now(timezone.utc)
    stmt = select(NotificationCampaign).where(
        NotificationCampaign.status == CampaignStatus.scheduled,
        NotificationCampaign.scheduled_at.is_not(None),
        NotificationCampaign.scheduled_at <= now,
    )
    due = list(db.scalars(stmt))
    for campaign in due:
        campaign.status = CampaignStatus.sending
    db.commit()
    return [c.id for c in due]
