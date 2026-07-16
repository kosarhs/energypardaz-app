"""
SQLAlchemy model for the `departments` table - spec §6 ("departments").

Just the table + a few rows seeded via migration for now, so `tickets` has
real department IDs to route to. Full admin CRUD (create/edit departments,
assign agents - spec §7 "GET/POST/PATCH /admin/departments") belongs to the
`admin` module, not built yet.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
