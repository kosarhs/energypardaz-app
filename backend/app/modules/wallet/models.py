"""
SQLAlchemy models for the `wallet` module - spec §6 ("wallets" and
"wallet_transactions") and §8 ("Wallet ... deposit only through the
payment gateway").

Balances/amounts use Postgres `NUMERIC` (mapped to Python's `Decimal`) -
never `FLOAT`/`REAL` - same financial-accuracy rule as `purchase`. All
amounts are in Toman.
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


class WalletTransactionType(str, enum.Enum):
    deposit = "deposit"
    withdraw = "withdraw"


class WalletTransactionStatus(str, enum.Enum):
    pending = "pending"
    success = "success"
    failed = "failed"


class Wallet(Base):
    __tablename__ = "wallets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), unique=True, nullable=False, index=True
    )
    balance: Mapped[Decimal] = mapped_column(MONEY_TOMAN, nullable=False, default=Decimal("0"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id"), nullable=False, index=True
    )
    type: Mapped[WalletTransactionType] = mapped_column(
        SAEnum(WalletTransactionType, name="wallet_transaction_type", native_enum=True), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(MONEY_TOMAN, nullable=False)
    status: Mapped[WalletTransactionStatus] = mapped_column(
        SAEnum(WalletTransactionStatus, name="wallet_transaction_status", native_enum=True),
        nullable=False,
        default=WalletTransactionStatus.pending,
    )
    # Will hold the real gateway's reference ID once a real gateway is
    # connected - null for now since MockPaymentGateway doesn't issue one.
    gateway_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
