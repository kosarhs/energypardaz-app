"""
Purchase endpoints - spec §7 ("Purchase") and behavior notes in §8 ("Quick
Purchase"), using the real time-of-use pricing engine (see pricing.py)
instead of the earlier placeholder. All money in Toman.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import block_mock_payment_endpoint, get_current_user
from app.db.session import get_db
from app.modules.bills.models import Bill
from app.modules.integrations.payment_gateway import get_payment_gateway
from app.modules.integrations.payment_gateway.config import resolve_zarinpal_urls
from app.modules.integrations.payment_gateway.zarinpal import PaymentConfigError, PaymentGatewayError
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
    OrderVerifyPaymentIn,
    OrderVerifyPaymentOut,
    PurchaseQuoteIn,
    PurchaseQuoteOut,
)
from app.modules.purchase.service import OrderAlreadyResolvedError, resolve_order_payment
from app.modules.transactions.models import PaymentRelatedType, PaymentTransactionStatus
from app.modules.transactions.service import get_payment_transaction, record_payment_transaction, resolve_payment_transaction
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


def _get_owned_order_or_404(
    db: Session, order_id: uuid.UUID, user_id: uuid.UUID, *, for_update: bool = False
) -> Order:
    stmt = select(Order).where(Order.id == order_id, Order.user_id == user_id)
    if for_update:
        stmt = stmt.with_for_update()
    order = db.scalar(stmt)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return order


def _redirect_url_for_gateway_ref(order_id: uuid.UUID, gateway_ref: str) -> str:
    """Rebuild the browser StartPay URL for an Authority we already issued - no new gateway request."""
    if (settings.PAYMENT_GATEWAY or "").strip().lower() == "zarinpal":
        return f"{resolve_zarinpal_urls().startpay_base_url}/{gateway_ref}"
    return f"https://fake-payment-gateway.local/pay/{order_id}"


def _create_gateway_payment_attempt(db: Session, order: Order, current_user: User) -> OrderPayOut:
    gateway = get_payment_gateway()
    try:
        redirect_url, gateway_ref = gateway.create_payment_redirect(
            order.id,
            order.calculated_price,
            callback_path=f"/payment/callback?kind=order&ref={order.id}",
            description=f"Order {order.id}",
        )
    except (PaymentGatewayError, PaymentConfigError):
        order.status = OrderStatus.failed
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to start the payment. Please try again in a moment.",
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
    Starts or resumes payment for an owned order.

    - `draft` / `failed`: new gateway request + new `payment_transactions` row.
    - `pending_payment`: if a pending attempt with a stored `gateway_ref`
      already exists, resume that same StartPay URL (do not mint a second
      Authority). Otherwise start a fresh attempt.
    - `paid` / `cancelled`: rejected.
    """
    order = _get_owned_order_or_404(db, order_id, current_user.id, for_update=True)

    if order.status in (OrderStatus.paid, OrderStatus.cancelled):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Order cannot be submitted for payment (current status: {order.status.value}).",
        )

    if order.status == OrderStatus.pending_payment:
        existing = get_payment_transaction(db, PaymentRelatedType.order_payment, order.id)
        if (
            existing is not None
            and existing.status == PaymentTransactionStatus.pending
            and existing.gateway_ref
        ):
            return OrderPayOut(
                redirect_url=_redirect_url_for_gateway_ref(order.id, existing.gateway_ref),
                message="Resuming existing payment attempt.",
            )
        return _create_gateway_payment_attempt(db, order, current_user)

    if order.status not in (OrderStatus.draft, OrderStatus.failed):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only draft or failed orders can be submitted for payment (current status: {order.status.value}).",
        )

    order.status = OrderStatus.pending_payment
    db.commit()
    db.refresh(order)
    return _create_gateway_payment_attempt(db, order, current_user)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    """
    User-initiated cancel. Only `pending_payment` becomes `cancelled`.
    Already-`cancelled` is idempotent. `paid` is never cancelled.
    `draft`/`failed` are rejected so those orders stay retryable via `/pay`.
    """
    order = _get_owned_order_or_404(db, order_id, current_user.id, for_update=True)

    if order.status == OrderStatus.cancelled:
        return order
    if order.status == OrderStatus.paid:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A paid order cannot be cancelled.",
        )
    if order.status != OrderStatus.pending_payment:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only pending_payment orders can be cancelled (current status: {order.status.value}).",
        )

    order.status = OrderStatus.cancelled
    db.commit()
    db.refresh(order)

    existing = get_payment_transaction(db, PaymentRelatedType.order_payment, order.id)
    if existing is not None and existing.status == PaymentTransactionStatus.pending:
        # PaymentTransaction has no `cancelled` status - mark the attempt failed.
        resolve_payment_transaction(
            db,
            PaymentRelatedType.order_payment,
            order.id,
            PaymentTransactionStatus.failed,
            gateway_ref=existing.gateway_ref,
        )

    return order


@router.post("/orders/{order_id}/mock-confirm-payment", response_model=OrderOut)
def mock_confirm_payment(
    order_id: uuid.UUID,
    payload: OrderConfirmPaymentIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _blocked: None = Depends(block_mock_payment_endpoint),
) -> Order:
    """
    DEV/TEST ONLY: stands in for the real payment gateway's webhook -
    exactly like wallet's `POST /wallet/transactions/{id}/mock-callback`.
    Lets you resolve one of YOUR OWN `pending_payment` orders to `paid` or
    `failed` by hand, without a real Zarinpal round trip - useful for
    testing order lifecycle/notifications/reports quickly. Automatically
    disabled (404) once a real gateway is configured or in production -
    see `block_mock_payment_endpoint` - since letting an authenticated
    user resolve their OWN order without ever actually paying would
    otherwise be a real fraud vector. For a REAL payment, use
    `POST /orders/{id}/verify-payment` instead (called by the frontend's
    `/payment/callback` page after Zarinpal redirects back).
    """
    order = _get_owned_order_or_404(db, order_id, current_user.id)

    try:
        order = resolve_order_payment(db, order, payload.status)
    except OrderAlreadyResolvedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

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


@router.post("/orders/{order_id}/verify-payment", response_model=OrderVerifyPaymentOut)
def verify_order_payment(
    order_id: uuid.UUID,
    payload: OrderVerifyPaymentIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderVerifyPaymentOut:
    """
    Called by our OWN frontend's `/payment/callback` landing page once
    Zarinpal redirects the user's browser back - never by Zarinpal itself
    (it can only redirect a browser, it can't call our API). Confirms the
    payment server-to-server via the gateway's `verify_payment()` - NOT the
    browser's own `Authority`/`Status` query params, which a forged
    redirect could fake - before ever marking the order paid.

    Idempotent: if this order was already resolved (e.g. the user
    refreshes the callback page, or Zarinpal's redirect fires twice), this
    returns the existing outcome without calling the gateway again or
    double-crediting anything.
    """
    order = _get_owned_order_or_404(db, order_id, current_user.id)

    if order.status == OrderStatus.paid:
        return OrderVerifyPaymentOut(order=order, verified=True, message="Payment already verified.")
    if order.status == OrderStatus.failed:
        return OrderVerifyPaymentOut(order=order, verified=False, message="Payment already marked as failed.")
    if order.status not in (OrderStatus.pending_payment, OrderStatus.cancelled):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Order is not awaiting payment (current status: {order.status.value}).",
        )

    txn_record = get_payment_transaction(
        db, PaymentRelatedType.order_payment, order.id, gateway_ref=payload.authority
    )
    if txn_record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The provided Authority does not match this order's payment request.",
        )

    try:
        verified, message = get_payment_gateway().verify_payment(payload.authority, order.calculated_price)
    except PaymentConfigError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to verify the payment. Please try again in a moment.",
        )

    if order.status == OrderStatus.cancelled and not verified:
        return OrderVerifyPaymentOut(order=order, verified=False, message=message)

    try:
        order = resolve_order_payment(db, order, OrderStatus.paid if verified else OrderStatus.failed)
    except OrderAlreadyResolvedError:
        # Lost a race with a concurrent verify call for the same order -
        # report whichever outcome actually landed, not an error.
        db.refresh(order)
        return OrderVerifyPaymentOut(
            order=order, verified=order.status == OrderStatus.paid, message="Payment already processed."
        )

    resolve_payment_transaction(
        db,
        PaymentRelatedType.order_payment,
        order.id,
        PaymentTransactionStatus.success if verified else PaymentTransactionStatus.failed,
        gateway_ref=payload.authority,
    )

    if verified:
        send_notification(
            db,
            user=current_user,
            channel=NotificationChannel.sms,
            template_key="order_payment_success",
            message=f"Your payment of {order.calculated_price:,.0f} Toman for order #{str(order.id)[:8]} was successful.",
            payload={"order_id": str(order.id), "amount": str(order.calculated_price)},
        )

    return OrderVerifyPaymentOut(order=order, verified=verified, message=message)
