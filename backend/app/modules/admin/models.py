"""
SQLAlchemy model for the `audit_logs` table - spec §6 ("audit_logs") and
§8 ("Audit log of all sensitive admin actions").

Owned by the `admin` module (not its own top-level module in spec §5's
repo layout) since every write to this table comes from an admin action.
Written via `record_audit_log()` (see audit.py) - never edited or deleted
through the API, since an editable audit trail isn't a real audit trail.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    # e.g. "user.update", "user.suspend", "user.role_change",
    # "department.create", "ticket.update", "wallet_withdrawal.approve",
    # "pricing_config.update" - short, dotted, machine-filterable.
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    # e.g. "user", "department", "ticket", "wallet_transaction", "pricing_config".
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    # Free-form details of what changed, e.g. {"is_active": [true, false]}.
    meta: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
