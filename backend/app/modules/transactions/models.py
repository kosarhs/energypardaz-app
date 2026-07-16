"""
SQLAlchemy model for the `payment_transactions` table - spec §6
("payment_transactions").

This is the payment-*gateway*-level audit trail, shared across every
module that actually talks to a payment gateway - right now that's wallet
deposits (`wallet_topup`) and Quick Purchase order payments
(`order_payment`), which is why `related_type` below only has those two
values (matching the spec's enum exactly). Wallet withdrawals are
deliberately NOT recorded here - they're manual/admin-approved payouts,
not something a payment gateway processes, so there's no gateway
transaction to audit.
"""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base

MONEY_TOMAN = Numeric(14, 2)


class PaymentRelatedType(str, enum.Enum):
    wallet_topup = "wallet_topup"
    order_payment = "order_payment"


class PaymentTransactionStatus(str, enum.Enum):
    pending = "pending"
    success = "success"
    failed = "failed"


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)

    # Points at either a wallet_transactions.id (wallet_topup) or an
    # orders.id (order_payment) - not a DB-level FK since it can reference
    # either table depending on `related_type`.
    related_type: Mapped[PaymentRelatedType] = mapped_column(
        SAEnum(PaymentRelatedType, name="payment_related_type", native_enum=True), nullable=False
    )
    related_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)

    amount: Mapped[Decimal] = mapped_column(MONEY_TOMAN, nullable=False)
    gateway: Mapped[str] = mapped_column(String(50), nullable=False)
    gateway_ref: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[PaymentTransactionStatus] = mapped_column(
        SAEnum(PaymentTransactionStatus, name="payment_transaction_status", native_enum=True),
        nullable=False,
        default=PaymentTransactionStatus.pending,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
