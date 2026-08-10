"""
Celery application - spec §4 ("Async job queue (Celery + Redis) for
anything slow ... bulk notifications. Never block an HTTP request on
these.") and §8 ("Admin broadcasts": fan-out sending + a periodic beat
task for scheduled campaigns).

Reuses the same Redis instance already running for OTP/rate-limiting
(`REDIS_URL`) as both broker and result backend - one moving part instead
of two, fine at this scale per spec §3's "Cache / Queue" note.

Three ways this process actually runs, all from the same codebase/image:
- `backend` (uvicorn): imports this to call `.delay(...)` on tasks, never
  executes task bodies itself.
- `celery_worker` (docker-compose): `celery -A app.core.celery_app worker`
  - actually runs task bodies.
- `celery_beat` (docker-compose): `celery -A app.core.celery_base worker`
  - ticks `beat_schedule` below, enqueuing tasks on schedule.

Task modules must be imported somewhere for Celery to know they exist;
`autodiscover_tasks` below finds `app.modules.notifications.tasks`
without every other module needing its own `tasks.py` yet.
"""

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings
from app.core.security import validate_jwt_secret_config
from app.modules.integrations.payment_gateway import validate_payment_gateway_config
from app.modules.integrations.sms_provider import validate_sms_provider_config

# Same startup-time checks as `main.py` - the worker/beat processes are the
# ones that actually call `send_sms` for most notifications (see
# `notifications/service.py`), so they need these guards just as much as
# the API process does.
validate_jwt_secret_config()
validate_sms_provider_config()
validate_payment_gateway_config()

celery_app = Celery(
    "electricity_platform",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    # A task raising should never look like a "success with no result" -
    # matters for `send_campaign_task`, whose failure marks the campaign
    # `failed` (see campaign_service.send_campaign_now) but should also
    # be visible in Celery's own accounting.
    task_track_started=True,
    broker_connection_retry_on_startup=True,
)

celery_app.autodiscover_tasks(["app.modules.notifications"])

# Spec §8: "a periodic Celery beat task that checks for due campaigns."
# Every minute is frequent enough that a `scheduled_at` is honored to
# within ~60s, without hammering Postgres with a query no human is ever
# waiting on faster than that.
celery_app.conf.beat_schedule = {
    "dispatch-due-scheduled-campaigns": {
        "task": "notifications.dispatch_due_scheduled_campaigns",
        "schedule": crontab(minute="*"),
    },
}
