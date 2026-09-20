"""Request/response shapes for the `invoices` endpoints - all money in Toman."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.invoices.models import InvoiceStatus, InvoiceType


class ProformaCreateIn(BaseModel):
    """
    Request a proforma either via `order_id` (the amount is taken from
    that order automatically) or via a manual `amount` - e.g. for a saved
    bill/subscription that hasn't gone through Quick Purchase yet. The
    `invoices` table has no separate `bill_id` column (spec §6), so a
    manual amount is the supported path for that "against a bill" case.
    """

    order_id: UUID | None = None
    amount: Decimal | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def check_one_source(self) -> "ProformaCreateIn":
        if self.order_id is None and self.amount is None:
            raise ValueError(
                "Provide either order_id (to invoice an existing order) or amount (for a manual proforma)."
            )
        return self


class ProformaQuoteItemIn(BaseModel):
    kwh: Decimal = Field(ge=0)
    rate: Decimal = Field(ge=0)
    subtotal: Decimal = Field(ge=0)


class ProformaQuoteBreakdownIn(BaseModel):
    off_peak: ProformaQuoteItemIn
    mid_peak: ProformaQuoteItemIn
    peak: ProformaQuoteItemIn
    green: ProformaQuoteItemIn
    uninterruptible: ProformaQuoteItemIn
    total: Decimal = Field(ge=0)


class ProformaQuotePdfIn(BaseModel):
    purchase_type: str = Field(pattern="^(cash|credit)$")
    total_price: Decimal = Field(gt=0)
    pricing_breakdown: ProformaQuoteBreakdownIn

class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    order_id: UUID | None
    type: InvoiceType
    number: str
    amount: Decimal
    status: InvoiceStatus
    pdf_url: str | None
    valid_until: date | None
    created_at: datetime
