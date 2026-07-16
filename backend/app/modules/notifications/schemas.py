"""Request/response shapes for the `notifications` endpoints."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.notifications.models import NotificationChannel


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
