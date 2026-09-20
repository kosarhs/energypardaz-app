"""
SQLAlchemy models for the `purchase` module - spec §6 ("orders" and
"pricing_config") and §4.5 ("pricing is data, not code").

Currency note: all money in this app is in **Toman**, never Rial - the
business's own pricing is quoted in Toman, so every money field/name here
follows that (e.g. `calculated_price`, not `amount_rial`). Money and energy
amounts use Postgres `NUMERIC` (mapped to Python's `Decimal`) - never
`FLOAT`/`REAL` - per the project's non-negotiable financial-accuracy rule.

`orders.energy_amount_mwh` from the spec's original generic sketch is
replaced here by three specific time-of-use fields
(`off_peak_kwh`/`mid_peak_kwh`/`peak_kwh`), per the business owner's real
pricing model - see `pricing.py`.
"""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base

MONEY_TOMAN = Numeric(14, 2)
ENERGY_KWH = Numeric(12, 3)


class PurchaseType(str, enum.Enum):
    "How the customer chooses to purchase electricity."

    cash = "cash"
    credit = "credit"


class OrderStatus(str, enum.Enum):
    """From spec §6 ("orders")."""

    draft = "draft"
    pending_payment = "pending_payment"
    paid = "paid"
    failed = "failed"
    cancelled = "cancelled"


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    bill_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("bills.id"), nullable=True)

    # Time-of-use consumption entered by the user - see pricing.py for how
    # these turn into calculated_price.
    off_peak_kwh: Mapped[Decimal] = mapped_column(ENERGY_KWH, nullable=False)
    mid_peak_kwh: Mapped[Decimal] = mapped_column(ENERGY_KWH, nullable=False)
    peak_kwh: Mapped[Decimal] = mapped_column(ENERGY_KWH, nullable=False)
    green_kwh: Mapped[Decimal] = mapped_column(ENERGY_KWH, nullable=False, server_default="0")
    uninterruptible_kwh: Mapped[Decimal] = mapped_column(ENERGY_KWH, nullable=False, server_default="0")

    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)

    calculated_price: Mapped[Decimal] = mapped_column(MONEY_TOMAN, nullable=False)
    pricing_breakdown: Mapped[dict] = mapped_column(JSONB, nullable=False)

    purchase_type: Mapped[PurchaseType] = mapped_column(
        SAEnum(PurchaseType, name="purchase_type", native_enum=True),
        nullable=False,
        default=PurchaseType.cash,
    )

    status: Mapped[OrderStatus] = mapped_column(
        SAEnum(OrderStatus, name="order_status", native_enum=True),
        nullable=False,
        default=OrderStatus.draft,
    )

    # Not in the spec's literal §6 column list - added so `GET
    # /admin/reports/sales` has a real "when did this sale complete"
    # timestamp to bucket by, instead of falling back to `created_at`
    # (which is when the order was *drafted*, not paid). Set once, the
    # moment status first becomes `paid` - see router.py's
    # `mock-confirm-payment` stub.
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class PricingConfig(Base):
    """
    Data-driven pricing parameters (spec §4.5 / §6). Seeded with the initial
    time-of-use rates by a migration (see alembic/versions/) - editable
    later via the admin pricing-config endpoint (not built yet), with no
    code change required.
    """

    __tablename__ = "pricing_config"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    value: Mapped[dict] = mapped_column(JSONB, nullable=False)

    # Nullable because the seed migration inserts these rows with no acting
    # admin user - the (not yet built) admin panel will set this on edits.
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

class CreditRequestStatus(str, enum.Enum):
    pending_review = "pending_review"
    approved = "approved"
    rejected = "rejected"


class CreditRequest(Base):
    __tablename__ = "credit_requests"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    off_peak_kwh: Mapped[Decimal] = mapped_column(ENERGY_KWH, nullable=False)
    mid_peak_kwh: Mapped[Decimal] = mapped_column(ENERGY_KWH, nullable=False)
    peak_kwh: Mapped[Decimal] = mapped_column(ENERGY_KWH, nullable=False)
    green_kwh: Mapped[Decimal] = mapped_column(ENERGY_KWH, nullable=False, server_default="0")
    uninterruptible_kwh: Mapped[Decimal] = mapped_column(ENERGY_KWH, nullable=False, server_default="0")
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    total_price: Mapped[Decimal] = mapped_column(MONEY_TOMAN, nullable=False)
    pricing_breakdown: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[CreditRequestStatus] = mapped_column(SAEnum(CreditRequestStatus, name="credit_request_status", native_enum=True), nullable=False, default=CreditRequestStatus.pending_review)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class CreditDebtStatus(str, enum.Enum):
    unpaid = "unpaid"
    paid = "paid"
    overdue = "overdue"


class CreditAccount(Base):
    __tablename__ = "credit_accounts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, unique=True, index=True)
    credit_limit: Mapped[Decimal] = mapped_column(MONEY_TOMAN, nullable=False)
    repayment_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class CreditDebt(Base):
    __tablename__ = "credit_debts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    credit_account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("credit_accounts.id"), nullable=False, index=True)
    order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False, unique=True, index=True)
    amount: Mapped[Decimal] = mapped_column(MONEY_TOMAN, nullable=False)
    purchase_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[CreditDebtStatus] = mapped_column(SAEnum(CreditDebtStatus, name="credit_debt_status", native_enum=True), nullable=False, default=CreditDebtStatus.unpaid)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delay_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
