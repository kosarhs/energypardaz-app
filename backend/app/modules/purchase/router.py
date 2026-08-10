"""
Purchase endpoints - spec §7 ("Purchase") and behavior notes in §8 ("Quick
Purchase"), using the real time-of-use pricing engine (see pricing.py)
instead of the earlier placeholder. All money in Toman.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.bills.models import Bill
from app.modules.integrations.payment_gateway import get_payment_gateway
from app.modules.purchase.models import Order, OrderStatus
from app.modules.purchase.pricing import (
    PricingConfigMissingError,
    PurchasePriceResult,
    calculate_purchase_price,
    get_rates_from_pricing_config,
)
from app.modules.notifications.models import NotificationChannel
from app.modules.notifications.service import send_notification
from app.modules.purchase.schemas import (
    OrderConfirmPaymentIn,
    OrderCreateIn,
    OrderOut,
    OrderPayOut,
    PurchaseQuoteIn,
    PurchaseQuoteOut,
)
from app.modules.transactions.models import PaymentRelatedType, PaymentTransactionStatus
from app.modules.transactions.service import record_payment_transaction, resolve_payment_transaction
from app.modules.users.models import User

router = APIRouter(prefix="/purchase", tags=["purchase"])


def _price_from_current_rates(
    db: Session, off_peak_kwh, mid_peak_kwh, peak_kwh
) -> PurchasePriceResult:
    try:
        rate_off_peak, rate_mid_peak, rate_peak = get_rates_from_pricing_config(db)
    except PricingConfigMissingError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Pricing configuration is missing. Please contact support.",
        )
    return calculate_purchase_price(off_peak_kwh, mid_peak_kwh, peak_kwh, rate_off_peak, rate_mid_peak, rate_peak)


def _get_owned_order_or_404(db: Session, order_id: uuid.UUID, user_id: uuid.UUID) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user_id))
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return order


@router.post("/quote", response_model=PurchaseQuoteOut)
def get_purchase_quote(
    payload: PurchaseQuoteIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PurchaseQuoteOut:
    """Pure price preview - reads pricing_config but never creates an order."""
    result = _price_from_current_rates(db, payload.off_peak_kwh, payload.mid_peak_kwh, payload.peak_kwh)
    return PurchaseQuoteOut(total_price=result.total_price, pricing_breakdown=result.breakdown)


@router.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    if payload.bill_id is not None:
        bill = db.scalar(select(Bill).where(Bill.id == payload.bill_id, Bill.user_id == current_user.id))
        if bill is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bill not found.")

    result = _price_from_current_rates(db, payload.off_peak_kwh, payload.mid_peak_kwh, payload.peak_kwh)

    order = Order(
        user_id=current_user.id,
        bill_id=payload.bill_id,
        off_peak_kwh=payload.off_peak_kwh,
        mid_peak_kwh=payload.mid_peak_kwh,
        peak_kwh=payload.peak_kwh,
        period_start=payload.period_start,
        period_end=payload.period_end,
        calculated_price=result.total_price,
        pricing_breakdown=result.breakdown,
        status=OrderStatus.draft,
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


@router.get("/orders", response_model=list[OrderOut])
def list_my_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Order]:
    return list(db.scalars(select(Order).where(Order.user_id == current_user.id).order_by(Order.created_at.desc())))


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    return _get_owned_order_or_404(db, order_id, current_user.id)


@router.post("/orders/{order_id}/pay", response_model=OrderPayOut)
def pay_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPayOut:
    """
    Stub for now - no real payment gateway has been chosen/set up yet
    (spec §13 checklist). This marks the order as pending_payment and hands
    back a fake redirect URL from MockPaymentGateway, so the rest of the
    flow can be built and tested against a predictable mock, exactly like
    MockSmsProvider for OTP codes. Also records a `payment_transactions`
    audit row (spec §6) - see `transactions/service.py`. There's no
    webhook yet to resolve it past `pending` - that arrives with a real
    gateway integration.
    """
    order = _get_owned_order_or_404(db, order_id, current_user.id)

    if order.status not in (OrderStatus.draft, OrderStatus.failed):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only draft or failed orders can be submitted for payment (current status: {order.status.value}).",
        )

    order.status = OrderStatus.pending_payment
    db.commit()
    db.refresh(order)

    gateway = get_payment_gateway()
    redirect_url, gateway_ref = gateway.create_payment_redirect(
        order.id,
        order.calculated_price,
        callback_path=f"/payment/callback?kind=order&ref={order.id}",
        description=f"Order {order.id}",
    )

    record_payment_transaction(
        db,
        user_id=current_user.id,
        related_type=PaymentRelatedType.order_payment,
        related_id=order.id,
        amount=order.calculated_price,
        gateway=gateway.name,
        gateway_ref=gateway_ref,
    )

    return OrderPayOut(redirect_url=redirect_url, message="Order marked as pending payment.")


@router.post("/orders/{order_id}/mock-confirm-payment", response_model=OrderOut)
def mock_confirm_payment(
    order_id: uuid.UUID,
    payload: OrderConfirmPaymentIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    """
    DEV/TEST ONLY: stands in for the real payment gateway's webhook, which
    doesn't exist yet - exactly like wallet's
    `POST /wallet/transactions/{id}/mock-callback`. Lets you resolve one of
    YOUR OWN `pending_payment` orders to `paid` or `failed`, so the order
    lifecycle can be tested end to end (and so `GET /admin/reports/sales`
    has real `paid` orders to aggregate) before a real gateway exists.
    """
    order = _get_owned_order_or_404(db, order_id, current_user.id)

    if order.status != OrderStatus.pending_payment:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only a pending_payment order can be confirmed (current status: {order.status.value}).",
        )

    order.status = payload.status
    if payload.status == OrderStatus.paid:
        order.paid_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(order)

    new_txn_status = (
        PaymentTransactionStatus.success if payload.status == OrderStatus.paid else PaymentTransactionStatus.failed
    )
    resolve_payment_transaction(db, PaymentRelatedType.order_payment, order.id, new_txn_status)

    if payload.status == OrderStatus.paid:
        send_notification(
            db,
            user=current_user,
            channel=NotificationChannel.sms,
            template_key="order_payment_success",
            message=f"Your payment of {order.calculated_price:,.0f} Toman for order #{str(order.id)[:8]} was successful.",
            payload={"order_id": str(order.id), "amount": str(order.calculated_price)},
        )

    return order
