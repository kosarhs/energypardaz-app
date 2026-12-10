"""
Order payment state transitions - spec §6 ("orders").

Kept separate from router.py, mirroring `wallet/service.py`'s
`resolve_transaction`, so both the DEV/TEST mock-confirm endpoint and the
real Zarinpal verify endpoint share identical, idempotent resolution rules
instead of each reimplementing "set status + paid_at" inline.
"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.modules.purchase.models import Order, OrderStatus
from app.modules.invoices.service import create_final_invoice_for_order

class OrderAlreadyResolvedError(ValueError):
    """Raised when trying to resolve an order that isn't `pending_payment` anymore."""


def resolve_order_payment(db: Session, order: Order, new_status: OrderStatus) -> Order:
    """
    Applies a `pending_payment` order's outcome.

    When the order becomes paid, its final invoice is created in
    the same database transaction.
    """
    if order.status != OrderStatus.pending_payment:
        raise OrderAlreadyResolvedError(
            f"Order already resolved (status: {order.status.value})."
        )

    order.status = new_status

    if new_status == OrderStatus.paid:
        order.paid_at = datetime.now(timezone.utc)
        create_final_invoice_for_order(db, order)

    db.add(order)
    db.commit()
    db.refresh(order)
    return order

from decimal import Decimal

from app.modules.purchase.models import CreditRequest, CreditRequestStatus
from app.modules.purchase.pricing import calculate_purchase_price, get_credit_rates_from_pricing_config


def create_credit_request(
    db: Session,
    user_id,
    off_peak_kwh: Decimal,
    mid_peak_kwh: Decimal,
    peak_kwh: Decimal,
    green_kwh: Decimal,
    uninterruptible_kwh: Decimal,
    period_start,
    period_end,
) -> CreditRequest:
    (
        rate_off_peak,
        rate_mid_peak,
        rate_peak,
        rate_green,
        rate_uninterruptible,
    ) = get_credit_rates_from_pricing_config(db)

    result = calculate_purchase_price(
        off_peak_kwh,
        mid_peak_kwh,
        peak_kwh,
        green_kwh,
        uninterruptible_kwh,
        rate_off_peak,
        rate_mid_peak,
        rate_peak,
        rate_green,
        rate_uninterruptible,
    )

    request = CreditRequest(
        user_id=user_id,
        off_peak_kwh=off_peak_kwh,
        mid_peak_kwh=mid_peak_kwh,
        peak_kwh=peak_kwh,
        green_kwh=green_kwh,
        uninterruptible_kwh=uninterruptible_kwh,
        period_start=period_start,
        period_end=period_end,
        total_price=result.total_price,
        pricing_breakdown=result.breakdown,
        status=CreditRequestStatus.pending_review,
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request
