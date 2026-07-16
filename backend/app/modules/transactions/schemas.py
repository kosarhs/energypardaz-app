"""Response shape for `GET /transactions` - spec §7 ("Transactions"). Read-only, no create/update schemas."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.transactions.models import PaymentRelatedType, PaymentTransactionStatus


class PaymentTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    related_type: PaymentRelatedType
    related_id: UUID
    amount: Decimal
    gateway: str
    gateway_ref: str
    status: PaymentTransactionStatus
    created_at: datetime
