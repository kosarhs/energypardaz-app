"""
Celery tasks for notification campaigns - spec §8 ("Admin broadcasts").

Each task opens its OWN `Session` (`SessionLocal()`) rather than reusing
one from a request, since a Celery worker runs in a separate process from
the FastAPI app that enqueued the task - there is no request-scoped
session to inherit. Always closed in a `finally`, mirroring `get_db()`.
"""

import logging
import uuid

from app.core.celery_app import celery_app
from app.db.session import SessionLocal
from app.modules.notifications.campaign_service import (
    dispatch_due_scheduled_campaigns,
    send_campaign_now,
)

logger = logging.getLogger("notifications.tasks")


@celery_app.task(name="notifications.send_campaign", bind=True, max_retries=2)
def send_campaign_task(self, campaign_id: str) -> None:
    """Fans a single campaign out to every resolved recipient. Enqueued either right away (`POST .../send` with no/past `scheduled_at`) or by `dispatch_due_scheduled_campaigns_task` once a scheduled campaign becomes due."""
    db = SessionLocal()
    try:
        send_campaign_now(db, uuid.UUID(campaign_id))
    except Exception as exc:
        logger.exception("send_campaign_task failed for campaign %s", campaign_id)
        raise self.retry(exc=exc, countdown=30) from exc
    finally:
        db.close()


@celery_app.task(name="notifications.dispatch_due_scheduled_campaigns")
def dispatch_due_scheduled_campaigns_task() -> list[str]:
    """Beat-scheduled (every minute, see celery_app.py): finds `scheduled` campaigns whose time has come and enqueues a `send_campaign_task` for each."""
    db = SessionLocal()
    try:
        due_ids = dispatch_due_scheduled_campaigns(db)
    finally:
        db.close()

    for campaign_id in due_ids:
        send_campaign_task.delay(str(campaign_id))
    return [str(cid) for cid in due_ids]
