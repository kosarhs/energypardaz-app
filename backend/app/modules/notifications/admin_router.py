"""
Admin endpoints for notification campaigns (broadcasts) - spec §7 ("Admin
- Notification Campaigns") and §8 ("Admin broadcasts").

Kept in its own router (not admin/router.py) since this module owns its
own data (`notification_campaigns`) end to end - consistent with the
modular-monolith principle (spec §4.2) that each module owns its own
routers/services/models. Mounted under the same `/admin/notifications`
prefix the spec's endpoint list uses.

RBAC: `dept_admin` and `super_admin` both get full access here - spec
§10's addendum explicitly calls this out as NOT `super_admin`-only, unlike
user/department/pricing management in admin/router.py.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import require_role
from app.core.uploads import save_campaign_image
from app.db.session import get_db
from app.modules.admin.audit import record_audit_log
from app.modules.notifications.campaign_service import (
    campaign_stats,
    is_campaign_expired,
    render_preview,
)
from app.modules.notifications.models import CampaignStatus, CampaignTargetType, NotificationCampaign
from app.modules.notifications.schemas import (
    CampaignImageUploadOut,
    NotificationCampaignCreateIn,
    NotificationCampaignOut,
    NotificationCampaignPreviewOut,
    NotificationCampaignStatsOut,
)
from app.modules.notifications.tasks import send_campaign_task
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/admin/notifications", tags=["admin-notifications"])

CAMPAIGN_ADMIN_ROLES = (UserRole.dept_admin, UserRole.super_admin)


def _to_out(campaign: NotificationCampaign) -> NotificationCampaignOut:
    # Built field-by-field (not `model_validate(campaign)`) because
    # `is_expired` is computed, not a real column - `model_validate`
    # would otherwise fail on that missing attribute.
    return NotificationCampaignOut(
        id=campaign.id,
        title=campaign.title,
        body=campaign.body,
        category=campaign.category,
        image_url=campaign.image_url,
        cta_label=campaign.cta_label,
        cta_link=campaign.cta_link,
        channels=list(campaign.channels),
        target_type=campaign.target_type,
        target_value=campaign.target_value,
        scheduled_at=campaign.scheduled_at,
        status=campaign.status,
        expires_at=campaign.expires_at,
        created_by=campaign.created_by,
        created_at=campaign.created_at,
        updated_at=campaign.updated_at,
        sent_at=campaign.sent_at,
        is_expired=is_campaign_expired(campaign),
    )


def _to_stats_out(db: Session, campaign: NotificationCampaign) -> NotificationCampaignStatsOut:
    base = _to_out(campaign)
    stats = campaign_stats(db, campaign.id)
    return NotificationCampaignStatsOut(**base.model_dump(), **stats)


def _get_campaign_or_404(db: Session, campaign_id: uuid.UUID) -> NotificationCampaign:
    campaign = db.get(NotificationCampaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
    return campaign


def _validate_target(payload: NotificationCampaignCreateIn, db: Session) -> None:
    if payload.target_type == CampaignTargetType.all_users:
        return
    if not payload.target_value:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"target_value is required when target_type is '{payload.target_type.value}'.",
        )
    if payload.target_type == CampaignTargetType.by_role:
        try:
            UserRole(payload.target_value)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"'{payload.target_value}' is not a known role.",
            )
    elif payload.target_type == CampaignTargetType.single_user:
        try:
            user_id = uuid.UUID(payload.target_value)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="target_value must be a valid user id."
            )
        if db.get(User, user_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user not found.")


@router.post("/campaigns", response_model=NotificationCampaignOut, status_code=status.HTTP_201_CREATED)
def create_campaign(
    payload: NotificationCampaignCreateIn,
    current_admin: User = Depends(require_role(*CAMPAIGN_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> NotificationCampaignOut:
    _validate_target(payload, db)

    campaign = NotificationCampaign(
        title=payload.title,
        body=payload.body,
        category=payload.category,
        image_url=payload.image_url,
        cta_label=payload.cta_label,
        cta_link=payload.cta_link,
        channels=payload.channels,
        target_type=payload.target_type,
        target_value=payload.target_value,
        scheduled_at=payload.scheduled_at,
        expires_at=payload.expires_at,
        status=CampaignStatus.draft,
        created_by=current_admin.id,
    )
    db.add(campaign)
    db.flush()
    record_audit_log(
        db,
        actor_user_id=current_admin.id,
        action="notification_campaign.create",
        entity_type="notification_campaign",
        entity_id=campaign.id,
        meta={"title": campaign.title, "category": campaign.category.value, "target_type": campaign.target_type.value},
    )
    db.commit()
    db.refresh(campaign)
    return _to_out(campaign)


@router.post("/campaigns/upload-image", response_model=CampaignImageUploadOut)
def upload_campaign_image(
    request: Request,
    file: UploadFile = File(...),
    current_admin: User = Depends(require_role(*CAMPAIGN_ADMIN_ROLES)),
) -> CampaignImageUploadOut:
    """Uploads a campaign banner image, returning an absolute URL to hand straight to `image_url` on create/update - no `notification_campaigns` row involved, so this never collides with `/campaigns/{campaign_id}` path matching."""
    relative_path = save_campaign_image(file)
    absolute_url = str(request.base_url).rstrip("/") + relative_path
    return CampaignImageUploadOut(url=absolute_url)


@router.get("/campaigns", response_model=list[NotificationCampaignStatsOut])
def list_campaigns(
    current_admin: User = Depends(require_role(*CAMPAIGN_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[NotificationCampaignStatsOut]:
    stmt = select(NotificationCampaign).order_by(NotificationCampaign.created_at.desc())
    return [_to_stats_out(db, c) for c in db.scalars(stmt)]


@router.get("/campaigns/{campaign_id}", response_model=NotificationCampaignStatsOut)
def get_campaign(
    campaign_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CAMPAIGN_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> NotificationCampaignStatsOut:
    campaign = _get_campaign_or_404(db, campaign_id)
    return _to_stats_out(db, campaign)


@router.post("/campaigns/{campaign_id}/preview", response_model=NotificationCampaignPreviewOut)
def preview_campaign(
    campaign_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CAMPAIGN_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> NotificationCampaignPreviewOut:
    """Renders exactly what would be sent, including a live recipient-count estimate - sends and persists nothing (spec §7)."""
    campaign = _get_campaign_or_404(db, campaign_id)
    return NotificationCampaignPreviewOut(**render_preview(db, campaign))


@router.post("/campaigns/{campaign_id}/send", response_model=NotificationCampaignOut)
def send_campaign(
    campaign_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CAMPAIGN_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> NotificationCampaignOut:
    """
    Sends now (via a Celery task - never blocks this request, spec §8),
    or marks the campaign `scheduled` if `scheduled_at` is still in the
    future - the beat task then picks it up and actually sends it once
    due. Only callable from `draft` or `scheduled` (re-sending an
    already-sent/sending/failed campaign isn't supported - create a new
    one instead).
    """
    campaign = _get_campaign_or_404(db, campaign_id)
    if campaign.status not in (CampaignStatus.draft, CampaignStatus.scheduled):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Campaign is already '{campaign.status.value}' and cannot be sent again.",
        )

    now = datetime.now(timezone.utc)
    if campaign.scheduled_at is not None and campaign.scheduled_at > now:
        campaign.status = CampaignStatus.scheduled
        db.commit()
    else:
        campaign.status = CampaignStatus.sending
        db.commit()
        send_campaign_task.delay(str(campaign.id))

    record_audit_log(
        db,
        actor_user_id=current_admin.id,
        action="notification_campaign.send",
        entity_type="notification_campaign",
        entity_id=campaign.id,
        meta={"resulting_status": campaign.status.value},
    )
    db.commit()
    db.refresh(campaign)
    return _to_out(campaign)


@router.delete("/campaigns/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_campaign(
    campaign_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CAMPAIGN_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> None:
    campaign = _get_campaign_or_404(db, campaign_id)
    if campaign.status not in (CampaignStatus.draft, CampaignStatus.scheduled):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Campaign is already '{campaign.status.value}' and can no longer be deleted.",
        )
    record_audit_log(
        db,
        actor_user_id=current_admin.id,
        action="notification_campaign.delete",
        entity_type="notification_campaign",
        entity_id=campaign.id,
        meta={"title": campaign.title},
    )
    db.delete(campaign)
    db.commit()
