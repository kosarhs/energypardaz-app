"""Request/response shapes for the `purchase` endpoints - all money in Toman."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.purchase.models import OrderStatus

CONFIRMABLE_STATUSES = (OrderStatus.paid, OrderStatus.failed)


def _ensure_at_least_one_positive(off_peak_kwh: Decimal, mid_peak_kwh: Decimal, peak_kwh: Decimal) -> None:
    if off_peak_kwh <= 0 and mid_peak_kwh <= 0 and peak_kwh <= 0:
        raise ValueError("At least one of off_peak_kwh, mid_peak_kwh, or peak_kwh must be greater than zero.")


class PurchaseQuoteIn(BaseModel):
    off_peak_kwh: Decimal = Field(ge=0)
    mid_peak_kwh: Decimal = Field(ge=0)
    peak_kwh: Decimal = Field(ge=0)

    @model_validator(mode="after")
    def check_positive(self) -> "PurchaseQuoteIn":
        _ensure_at_least_one_positive(self.off_peak_kwh, self.mid_peak_kwh, self.peak_kwh)
        return self


class PurchaseQuoteOut(BaseModel):
    total_price: Decimal
    pricing_breakdown: dict[str, Any]


class OrderCreateIn(BaseModel):
    bill_id: UUID | None = None
    # Optional for older clients; current frontend sends cash vs credit.
    # This backend only creates cash orders here — credit uses /credit-requests
    # when that route exists. Extra/unknown fields stay ignored (Pydantic default).
    purchase_type: str | None = None
    off_peak_kwh: Decimal = Field(ge=0)
    mid_peak_kwh: Decimal = Field(ge=0)
    peak_kwh: Decimal = Field(ge=0)
    period_start: date
    period_end: date

    @model_validator(mode="after")
    def check_business_rules(self) -> "OrderCreateIn":
        _ensure_at_least_one_positive(self.off_peak_kwh, self.mid_peak_kwh, self.peak_kwh)
        if self.period_end < self.period_start:
            raise ValueError("period_end cannot be before period_start.")
        if self.purchase_type is not None and self.purchase_type not in ("cash", "credit"):
            raise ValueError("purchase_type must be 'cash' or 'credit'.")
        return self


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    bill_id: UUID | None
    off_peak_kwh: Decimal
    mid_peak_kwh: Decimal
    peak_kwh: Decimal
    period_start: date
    period_end: date
    # The DB column is `calculated_price` (matches spec §6's table
    # definition), but every order response exposes it as `total_price` -
    # the same name POST /purchase/quote already uses for this exact value -
    # so callers never have to remember two different names for one price.
    total_price: Decimal = Field(validation_alias="calculated_price", serialization_alias="total_price")
    pricing_breakdown: dict[str, Any]
    status: OrderStatus
    paid_at: datetime | None
    created_at: datetime
    updated_at: datetime


class OrderPayOut(BaseModel):
    redirect_url: str
    message: str


class OrderConfirmPaymentIn(BaseModel):
    """DEV/TEST ONLY - stands in for a real gateway webhook, exactly like wallet's MockCallbackIn."""

    status: OrderStatus

    @model_validator(mode="after")
    def only_paid_or_failed(self) -> "OrderConfirmPaymentIn":
        if self.status not in CONFIRMABLE_STATUSES:
            raise ValueError("status must be 'paid' or 'failed'.")
        return self


class OrderVerifyPaymentIn(BaseModel):
    """
    Sent by our OWN frontend's `/payment/callback` page - `authority` is
    Zarinpal's `Authority` query param from the redirect, checked against
    what was actually issued for this order before ever trusting it.
    """

    authority: str


class OrderVerifyPaymentOut(BaseModel):
    order: OrderOut
    verified: bool
    message: str
