"""
SQLAlchemy model for the `invoices` table - spec §6 ("invoices").

Only `proforma` invoices are ever created directly by a user (via
POST /invoices/proforma) right now. Auto-converting a proforma to `final`
on real payment confirmation (spec §8) isn't wired up yet - that depends
on a real payment gateway webhook, which doesn't exist yet (see the
`purchase`/`wallet` mock-payment stubs).
"""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base

MONEY_TOMAN = Numeric(14, 2)


class InvoiceType(str, enum.Enum):
    proforma = "proforma"
    final = "final"


class InvoiceStatus(str, enum.Enum):
    open = "open"
    closed = "closed"
    cancelled = "cancelled"


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=True)

    type: Mapped[InvoiceType] = mapped_column(
        SAEnum(InvoiceType, name="invoice_type", native_enum=True), nullable=False
    )
    # Human-readable unique tracking number shown to the user (spec §8) -
    # e.g. "PF-20260716-9E1F2A3B" - never the raw UUID.
    number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(MONEY_TOMAN, nullable=False)
    snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[InvoiceStatus] = mapped_column(
        SAEnum(InvoiceStatus, name="invoice_status", native_enum=True),
        nullable=False,
        default=InvoiceStatus.open,
    )
    # The PDF itself is generated on demand by GET /invoices/{id}/pdf, not
    # stored as a static file anywhere yet - this just holds that same
    # relative path for convenience/forward-compatibility with the spec's
    # column.
    pdf_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
