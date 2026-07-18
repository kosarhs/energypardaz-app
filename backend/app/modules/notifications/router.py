"""
Notification endpoints - spec §7 ("Notifications") and §8 ("Notification
center with 'mark as read'"). Rows are created elsewhere, by
`send_notification()` (service.py) - this module only ever reads them back
and marks them read; see auth/wallet/purchase/tickets/admin routers for
where notifications actually get triggered.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.notifications.campaign_service import is_campaign_expired
from app.modules.notifications.models import Notification
from app.modules.notifications.schemas import NotificationCampaignSummaryOut, NotificationOut
from app.modules.users.models import User

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _to_out(notification: Notification) -> NotificationOut:
    # Built field-by-field (not a bare `NotificationOut.model_validate(...)`)
    # because `campaign.is_expired` is computed, not a real column -
    # `model_validate` can't fill it in on its own. `notification.campaign`
    # is loaded via the model's `lazy="joined"` relationship, so this never
    # triggers an extra query per row.
    campaign_out = None
    if notification.campaign is not None:
        campaign_out = NotificationCampaignSummaryOut(
            id=notification.campaign.id,
            category=notification.campaign.category,
            image_url=notification.campaign.image_url,
            cta_label=notification.campaign.cta_label,
            cta_link=notification.campaign.cta_link,
            is_expired=is_campaign_expired(notification.campaign),
        )
    return NotificationOut(
        id=notification.id,
        channel=notification.channel,
        template_key=notification.template_key,
        payload=notification.payload,
        status=notification.status,
        sent_at=notification.sent_at,
        is_read=notification.is_read,
        read_at=notification.read_at,
        created_at=notification.created_at,
        campaign_id=notification.campaign_id,
        campaign=campaign_out,
    )


@router.get("", response_model=list[NotificationOut])
def list_my_notifications(
    is_read: bool | None = Query(default=None, description="true = only read, false = only unread, omitted = all."),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationOut]:
    stmt = select(Notification).where(Notification.user_id == current_user.id)
    if is_read is not None:
        stmt = stmt.where(Notification.is_read == is_read)
    stmt = stmt.order_by(Notification.created_at.desc())
    return [_to_out(n) for n in db.scalars(stmt)]


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationOut:
    notification = db.scalar(
        select(Notification).where(Notification.id == notification_id, Notification.user_id == current_user.id)
    )
    if notification is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")

    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notification)
    return _to_out(notification)
