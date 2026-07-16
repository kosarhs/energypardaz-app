"""
SQLAlchemy model for the `bills` table - spec §6 ("bills").

A "bill" here is not an actual invoice or payment. It's a saved reference to
one of the user's real-world electricity subscriptions (identified by a
"subscription_id", i.e. شناسه قبض) with a nickname (`label`) the user chose
themselves - e.g. "Factory 2 - Main Line". Users can save several of these
(one per site/subscription) and reuse them later in Quick Purchase, proforma
requests, etc. (not built yet).
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class Bill(Base):
    __tablename__ = "bills"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )

    label: Mapped[str] = mapped_column(String(150), nullable=False)
    subscription_id: Mapped[str] = mapped_column(String(100), nullable=False)
    meter_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
