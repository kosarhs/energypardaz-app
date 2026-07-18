"""
`send_notification()` is the one place every other module calls to both
record a `notifications` row (spec §6) AND actually deliver it on
channels that have a real (mock, for now) sender wired up - see
auth/router.py, wallet/router.py, purchase/router.py, tickets/router.py,
and admin/router.py for the trigger call sites (OTP sent, payment
succeeds, ticket status changes).

Deliberately defensive: by the time this is called, the OTP/payment/
status-change it's notifying about has ALREADY happened and (for payments
and status changes) already been committed - a notification failing to
send is a lesser problem than that, and must never turn into a 500 for an
action that otherwise succeeded. Every exception here is caught and
logged, never re-raised.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.modules.integrations.sms_provider import get_sms_provider
from app.modules.notifications.models import Notification, NotificationChannel
from app.modules.users.models import User

logger = logging.getLogger("notifications")


def send_notification(
    db: Session,
    *,
    user: User,
    channel: NotificationChannel,
    template_key: str,
    message: str,
    payload: dict[str, Any] | None = None,
    campaign_id: uuid.UUID | None = None,
) -> Notification | None:
    notification = Notification(
        user_id=user.id,
        channel=channel,
        template_key=template_key,
        payload=payload or {},
        status="pending",
        campaign_id=campaign_id,
    )
    try:
        db.add(notification)
        db.commit()
        db.refresh(notification)
    except Exception:
        logger.exception("Failed to record notification (template=%s, user=%s)", template_key, user.id)
        db.rollback()
        return None

    if channel == NotificationChannel.sms:
        try:
            get_sms_provider().send_sms(user.phone_number, message)
            notification.status = "sent"
        except Exception:
            logger.exception("Failed to send SMS notification %s", notification.id)
            notification.status = "failed"
    else:
        # push/email: no real sender exists yet (spec §9/§13, Phase 2).
        # in_app: the row existing here, visible via GET /notifications,
        # IS the delivery - there's no separate send step for it.
        notification.status = "sent"

    notification.sent_at = datetime.now(timezone.utc)
    try:
        db.commit()
        db.refresh(notification)
    except Exception:
        logger.exception("Failed to finalize notification status for %s", notification.id)
        db.rollback()

    return notification
