"""Request/response shapes for the `purchase` endpoints - all money in Toman."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.purchase.models import OrderStatus, PurchaseType

CONFIRMABLE_STATUSES = (OrderStatus.paid, OrderStatus.failed)


def _ensure_at_least_one_positive(
    off_peak_kwh: Decimal,
    mid_peak_kwh: Decimal,
    peak_kwh: Decimal,
    green_kwh: Decimal,
    uninterruptible_kwh: Decimal,
) -> None:
    if all(
        value <= 0
        for value in (
            off_peak_kwh,
            mid_peak_kwh,
            peak_kwh,
            green_kwh,
            uninterruptible_kwh,
        )
    ):
        raise ValueError(
            "At least one of off_peak_kwh, mid_peak_kwh, peak_kwh, green_kwh, "
            "or uninterruptible_kwh must be greater than zero."
        )


class PurchaseQuoteIn(BaseModel):
    off_peak_kwh: Decimal = Field(ge=0)
    mid_peak_kwh: Decimal = Field(ge=0)
    peak_kwh: Decimal = Field(ge=0)
    green_kwh: Decimal = Field(ge=0)
    uninterruptible_kwh: Decimal = Field(ge=0)

    @model_validator(mode="after")
    def check_positive(self) -> "PurchaseQuoteIn":
        _ensure_at_least_one_positive(self.off_peak_kwh, self.mid_peak_kwh, self.peak_kwh, self.green_kwh, self.uninterruptible_kwh)
        return self


class PurchasePriceQuoteOut(BaseModel):
    total_price: Decimal
    pricing_breakdown: dict[str, Any]


class PurchaseQuoteOut(BaseModel):
    cash: PurchasePriceQuoteOut
    credit: PurchasePriceQuoteOut
    green_eligibility_kwh: Decimal


class OrderCreateIn(BaseModel):
    purchase_type: PurchaseType = PurchaseType.cash
    bill_id: UUID | None = None
    off_peak_kwh: Decimal = Field(ge=0)
    mid_peak_kwh: Decimal = Field(ge=0)
    peak_kwh: Decimal = Field(ge=0)
    green_kwh: Decimal = Field(ge=0)
    uninterruptible_kwh: Decimal = Field(ge=0)
    period_start: date
    period_end: date

    @model_validator(mode="after")
    def check_business_rules(self) -> "OrderCreateIn":
        _ensure_at_least_one_positive(self.off_peak_kwh, self.mid_peak_kwh, self.peak_kwh, self.green_kwh, self.uninterruptible_kwh)
        if self.period_end < self.period_start:
            raise ValueError("period_end cannot be before period_start.")
        return self


class OrderOut(BaseModel):
    purchase_type: PurchaseType
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    bill_id: UUID | None
    off_peak_kwh: Decimal
    mid_peak_kwh: Decimal
    peak_kwh: Decimal
    period_start: date
    period_end: date
    # The DB column is `calculated_price` (matches spec آ§6's table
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



class CreditRequestCreateIn(BaseModel):
    off_peak_kwh: Decimal = Field(ge=0)
    mid_peak_kwh: Decimal = Field(ge=0)
    peak_kwh: Decimal = Field(ge=0)
    green_kwh: Decimal = Field(ge=0)
    uninterruptible_kwh: Decimal = Field(ge=0)
    period_start: date
    period_end: date

    @model_validator(mode="after")
    def check_business_rules(self) -> "CreditRequestCreateIn":
        _ensure_at_least_one_positive(self.off_peak_kwh, self.mid_peak_kwh, self.peak_kwh, self.green_kwh, self.uninterruptible_kwh)
        if self.period_end < self.period_start:
            raise ValueError("period_end cannot be before period_start.")
        return self


class CreditRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    off_peak_kwh: Decimal
    mid_peak_kwh: Decimal
    peak_kwh: Decimal
    green_kwh: Decimal
    uninterruptible_kwh: Decimal
    period_start: date
    period_end: date
    total_price: Decimal
    pricing_breakdown: dict[str, Any]
    status: str
    created_at: datetime
    updated_at: datetime


class CreditAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    has_account: bool
    credit_limit: Decimal
    credit_used: Decimal
    credit_remaining: Decimal
    current_debt: Decimal
    overdue_debt: Decimal
    next_due_date: date | None
    latest_request_status: str | None




