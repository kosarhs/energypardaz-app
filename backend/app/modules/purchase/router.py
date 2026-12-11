"""
Purchase endpoints - spec ط¢آ§7 ("Purchase") and behavior notes in ط¢آ§8
("Quick Purchase"), using the real time-of-use pricing engine.

All money is in Toman.
"""

import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from app.modules.invoices.service import create_final_invoice_for_order
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import block_mock_payment_endpoint, get_current_user, require_role
from app.db.session import get_db
from app.modules.bills.models import Bill
from app.modules.integrations.payment_gateway import get_payment_gateway
from app.modules.integrations.payment_gateway.zarinpal import (
    PaymentConfigError,
    PaymentGatewayError,
)
from app.modules.notifications.models import NotificationChannel
from app.modules.notifications.service import send_notification
from app.modules.purchase.models import CreditAccount, CreditDebt, CreditDebtStatus, CreditRequest, CreditRequestStatus, Order, OrderStatus, PurchaseType
from app.modules.purchase.pricing import (
    PricingConfigMissingError,
    PurchasePriceResult,
    calculate_purchase_price,
    calculate_purchase_quotes_from_pricing_config,
    get_credit_rates_from_pricing_config,
    get_rates_from_pricing_config,
    get_rates_updated_at,
)
from app.modules.purchase.schemas import (
    OrderConfirmPaymentIn,
    OrderCreateIn,
    OrderOut,
    OrderPayOut,
    OrderVerifyPaymentIn,
    OrderVerifyPaymentOut,
    PurchasePriceQuoteOut,
    PurchaseQuoteIn,
    CreditRequestCreateIn,
    CreditRequestOut,
    CreditAccountOut,
    PurchaseQuoteOut,
)
from app.modules.purchase.service import (
    OrderAlreadyResolvedError,
    create_credit_request,
    resolve_order_payment,
)
from app.modules.transactions.models import (
    PaymentRelatedType,
    PaymentTransaction,
    PaymentTransactionStatus,
)
from app.modules.transactions.service import (
    get_payment_transaction_by_gateway_ref,
    record_payment_transaction,
)
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/purchase", tags=["purchase"])
@router.get("/rates")
def get_purchase_rates(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        rates = get_rates_from_pricing_config(db)
        updated_at = get_rates_updated_at(db)
    except PricingConfigMissingError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Pricing configuration is missing. Please contact support.",
        )

    return {
        "off_peak": str(rates[0]),
        "mid_peak": str(rates[1]),
        "peak": str(rates[2]),
        "green": str(rates[3]),
        "uninterruptible": str(rates[4]),
        "updated_at": updated_at.isoformat(),
    }

def _price_from_current_rates(
    db: Session,
    off_peak_kwh,
    mid_peak_kwh,
    peak_kwh,
    green_kwh,
    uninterruptible_kwh,
) -> PurchasePriceResult:
    try:
        (
            rate_off_peak,
            rate_mid_peak,
            rate_peak,
            rate_green,
            rate_uninterruptible,
        ) = get_rates_from_pricing_config(db)
    except PricingConfigMissingError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Pricing configuration is missing. Please contact support.",
        )

    return calculate_purchase_price(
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


def _price_from_purchase_type(
    db: Session,
    purchase_type: PurchaseType,
    off_peak_kwh,
    mid_peak_kwh,
    peak_kwh,
    green_kwh,
    uninterruptible_kwh,
) -> PurchasePriceResult:
    if purchase_type is PurchaseType.cash:
        return _price_from_current_rates(
            db,
            off_peak_kwh,
            mid_peak_kwh,
            peak_kwh,
            green_kwh,
            uninterruptible_kwh,
        )

    try:
        (
            rate_off_peak,
            rate_mid_peak,
            rate_peak,
            rate_green,
            rate_uninterruptible,
        ) = get_credit_rates_from_pricing_config(db)
    except PricingConfigMissingError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Pricing configuration is missing. Please contact support.",
        )

    return calculate_purchase_price(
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

def _get_owned_order_or_404(
    db: Session,
    order_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Order:
    order = db.scalar(
        select(Order).where(
            Order.id == order_id,
            Order.user_id == user_id,
        )
    )

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )

    return order


def _set_transaction_status(
    db: Session,
    transaction: PaymentTransaction,
    new_status: PaymentTransactionStatus,
) -> PaymentTransaction:
    """
    Resolve exactly the transaction represented by the current gateway
    Authority.

    We update by transaction primary key because one order can have
    multiple payment attempts after retries.
    """
    transaction.status = new_status
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return transaction


def _has_other_pending_transaction(
    db: Session,
    order_id: uuid.UUID,
    exclude_transaction_id: uuid.UUID,
) -> bool:
    """
    Return True when this order still has another pending payment attempt.
    """
    transaction_id = db.scalar(
        select(PaymentTransaction.id)
        .where(
            PaymentTransaction.related_type == PaymentRelatedType.order_payment,
            PaymentTransaction.related_id == order_id,
            PaymentTransaction.status == PaymentTransactionStatus.pending,
            PaymentTransaction.id != exclude_transaction_id,
        )
        .limit(1)
    )

    return transaction_id is not None


@router.post("/quote", response_model=PurchaseQuoteOut)
def get_quote(
    payload: PurchaseQuoteIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PurchaseQuoteOut:
    """Pure price preview - reads pricing_config but never creates an order."""
    normal_consumption_kwh = payload.off_peak_kwh + payload.mid_peak_kwh + payload.peak_kwh
    green_eligibility_kwh = max((normal_consumption_kwh - Decimal("1000")) * Decimal("0.04"), Decimal("0"))
    try:
        quotes = calculate_purchase_quotes_from_pricing_config(
            db,
            payload.off_peak_kwh,
            payload.mid_peak_kwh,
            payload.peak_kwh,
            payload.green_kwh,
            payload.uninterruptible_kwh,
        )
    except PricingConfigMissingError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Pricing configuration is missing. Please contact support.",
        )

    return PurchaseQuoteOut(
        cash=PurchasePriceQuoteOut(
            total_price=quotes["cash"].total_price,
            pricing_breakdown=quotes["cash"].breakdown,
        ),
        credit=PurchasePriceQuoteOut(
            total_price=quotes["credit"].total_price,
            pricing_breakdown=quotes["credit"].breakdown,
        ),
       green_eligibility_kwh=green_eligibility_kwh,

    )

@router.get("/credit-account", response_model=CreditAccountOut)
def get_my_credit_account(current_user: User = Depends(require_role(UserRole.customer)), db: Session = Depends(get_db)) -> dict:
    account = db.scalar(select(CreditAccount).where(CreditAccount.user_id == current_user.id))
    latest_request = db.scalar(select(CreditRequest).where(CreditRequest.user_id == current_user.id).order_by(CreditRequest.created_at.desc()).limit(1))
    if account is None:
        return {"has_account": False, "credit_limit": 0, "credit_used": 0, "credit_remaining": 0, "current_debt": 0, "overdue_debt": 0, "next_due_date": None, "latest_request_status": latest_request.status.value if latest_request else None}
    debts = db.scalars(select(CreditDebt).where(CreditDebt.credit_account_id == account.id, CreditDebt.status.in_([CreditDebtStatus.unpaid, CreditDebtStatus.overdue]))).all()
    current_debt = sum((d.amount for d in debts if d.status == CreditDebtStatus.unpaid), Decimal("0"))
    overdue_debt = sum((d.amount for d in debts if d.status == CreditDebtStatus.overdue), Decimal("0"))
    credit_used = current_debt + overdue_debt
    due_dates = [d.due_date for d in debts]
    return {"has_account": True, "credit_limit": account.credit_limit, "credit_used": credit_used, "credit_remaining": max(account.credit_limit - credit_used, Decimal("0")), "current_debt": current_debt, "overdue_debt": overdue_debt, "next_due_date": min(due_dates) if due_dates else None, "latest_request_status": latest_request.status.value if latest_request else None}

@router.post("/credit-requests", response_model=CreditRequestOut, status_code=status.HTTP_201_CREATED)
def create_credit_purchase_request(
    payload: CreditRequestCreateIn | None = None,
    current_user: User = Depends(require_role(UserRole.customer)),
    db: Session = Depends(get_db),
) -> CreditRequest:
    latest_request = db.scalar(
        select(CreditRequest)
        .where(CreditRequest.user_id == current_user.id)
        .order_by(CreditRequest.created_at.desc())
        .limit(1)
    )
    if latest_request is not None and latest_request.status == CreditRequestStatus.pending_review:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="غŒع© ط¯ط±ط®ظˆط§ط³طھ ط§ط¹طھط¨ط§ط± ط¯ط± ط­ط§ظ„ ط¨ط±ط±ط³غŒ ط¯ط§ط±غŒط¯.")
    if payload is None:
        request = CreditRequest(
            user_id=current_user.id,
            off_peak_kwh=Decimal("0"),
            mid_peak_kwh=Decimal("0"),
            peak_kwh=Decimal("0"),
            green_kwh=Decimal("0"),
            uninterruptible_kwh=Decimal("0"),
            period_start=datetime.now().date(),
            period_end=datetime.now().date(),
            total_price=Decimal("0"),
            pricing_breakdown={},
            status=CreditRequestStatus.pending_review,
        )
        db.add(request)
        db.commit()
        db.refresh(request)
        return request
    try:
        return create_credit_request(
            db,
            current_user.id,
            payload.off_peak_kwh,
            payload.mid_peak_kwh,
            payload.peak_kwh,
            payload.green_kwh,
            payload.uninterruptible_kwh,
            payload.period_start,
            payload.period_end,
        )
    except PricingConfigMissingError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Pricing configuration is missing. Please contact support.",
        )

@router.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    if payload.bill_id is not None:
        bill = db.scalar(
            select(Bill).where(
                Bill.id == payload.bill_id,
                Bill.user_id == current_user.id,
            )
        )
        if bill is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Bill not found.",
            )

    result = _price_from_purchase_type(
        db,
        payload.purchase_type,
        payload.off_peak_kwh,
        payload.mid_peak_kwh,
        payload.peak_kwh,
        payload.green_kwh,
        payload.uninterruptible_kwh,
    )

    credit_account = None
    if payload.purchase_type == PurchaseType.credit:
        credit_account = db.scalar(
            select(CreditAccount)
            .where(CreditAccount.user_id == current_user.id)
            .with_for_update()
        )
        if credit_account is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Credit account not found.",
            )

        debts = db.scalars(
            select(CreditDebt).where(
                CreditDebt.credit_account_id == credit_account.id,
                CreditDebt.status.in_(
                    [CreditDebtStatus.unpaid, CreditDebtStatus.overdue]
                ),
            )
        ).all()
        credit_used = sum(
            (debt.amount for debt in debts),
            Decimal("0"),
        )
        credit_remaining = credit_account.credit_limit - credit_used
        if result.total_price > credit_remaining:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Credit limit exceeded.",
            )

    order = Order(
        user_id=current_user.id,
        bill_id=payload.bill_id,
        purchase_type=payload.purchase_type,
        off_peak_kwh=payload.off_peak_kwh,
        mid_peak_kwh=payload.mid_peak_kwh,
        peak_kwh=payload.peak_kwh,
        green_kwh=payload.green_kwh,
        uninterruptible_kwh=payload.uninterruptible_kwh,
        period_start=payload.period_start,
        period_end=payload.period_end,
        calculated_price=result.total_price,
        pricing_breakdown=result.breakdown,
        status=OrderStatus.draft,
    )

    db.add(order)
    db.flush()

    if credit_account is not None:
        purchase_date = datetime.utcnow()
        db.add(
            CreditDebt(
                credit_account_id=credit_account.id,
                order_id=order.id,
                amount=result.total_price,
                purchase_date=purchase_date,
                due_date=purchase_date.date()
                + timedelta(days=credit_account.repayment_days),
                status=CreditDebtStatus.unpaid,
            )
        )

    db.commit()
    db.refresh(order)
    return order

@router.get("/orders", response_model=list[OrderOut])
def list_my_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .where(Order.user_id == current_user.id)
            .order_by(Order.created_at.desc())
        )
    )


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    return _get_owned_order_or_404(
        db,
        order_id,
        current_user.id,
    )


@router.post("/orders/{order_id}/pay", response_model=OrderPayOut)
def pay_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPayOut:
    """
    Start a real payment attempt through the configured payment gateway.

    A draft order or a previously failed order may start a new payment
    attempt. A pending order cannot start another attempt through this
    endpoint.
    """
    order = _get_owned_order_or_404(
        db,
        order_id,
        current_user.id,
    )

    if order.status not in (
        OrderStatus.draft,
        OrderStatus.failed,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only draft or failed orders can be submitted for payment "
                f"(current status: {order.status.value})."
            ),
        )

    order.status = OrderStatus.pending_payment
    db.commit()
    db.refresh(order)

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

    return OrderPayOut(
        redirect_url=redirect_url,
        message="Order marked as pending payment.",
    )


@router.post("/orders/{order_id}/continue-payment", response_model=OrderPayOut)
def continue_order_payment(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPayOut:
    """
    Resume the latest pending payment attempt for an order.

    This never creates a new payment attempt. It reuses the existing
    gateway reference stored in payment_transactions.
    """
    order = _get_owned_order_or_404(
        db,
        order_id,
        current_user.id,
    )

    if order.status != OrderStatus.pending_payment:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Order is not awaiting payment "
                f"(current status: {order.status.value})."
            ),
        )

    pending_transaction = db.scalar(
        select(PaymentTransaction)
        .where(
            PaymentTransaction.related_type == PaymentRelatedType.order_payment,
            PaymentTransaction.related_id == order.id,
            PaymentTransaction.status == PaymentTransactionStatus.pending,
        )
        .order_by(PaymentTransaction.created_at.desc())
        .limit(1)
    )

    if pending_transaction is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No pending payment attempt was found for this order.",
        )

    gateway = get_payment_gateway()

    if pending_transaction.gateway != gateway.name:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "The payment gateway for this attempt is no longer available. "
                "Please contact support."
            ),
        )

    try:
        redirect_url = gateway.get_payment_redirect_url(
            pending_transaction.gateway_ref,
        )
    except (PaymentGatewayError, PaymentConfigError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to continue the payment. Please try again in a moment.",
        )

    return OrderPayOut(
        redirect_url=redirect_url,
        message="Continuing the existing payment attempt.",
    )

@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    """
    Cancel an order that has not been successfully paid.

    Existing payment transactions are kept unchanged for audit purposes.
    They are never marked as "cancelled" because that is not a supported
    PaymentTransactionStatus.
    """
    order = _get_owned_order_or_404(
        db,
        order_id,
        current_user.id,
    )

    if order.status == OrderStatus.paid:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A paid order cannot be cancelled.",
        )

    if order.status == OrderStatus.cancelled:
        return order

    if order.status not in (
        OrderStatus.draft,
        OrderStatus.pending_payment,
        OrderStatus.failed,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This order cannot be cancelled "
                f"(current status: {order.status.value})."
            ),
        )

    order.status = OrderStatus.cancelled
    db.add(order)
    db.commit()
    db.refresh(order)

    return order
@router.post("/orders/{order_id}/mock-confirm-payment", response_model=OrderOut)
def mock_confirm_payment(
    order_id: uuid.UUID,
    payload: OrderConfirmPaymentIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _blocked: None = Depends(block_mock_payment_endpoint),
) -> Order:
    """DEV/TEST ONLY."""
    order = _get_owned_order_or_404(
        db,
        order_id,
        current_user.id,
    )

    try:
        order = resolve_order_payment(
            db,
            order,
            payload.status,
        )
    except OrderAlreadyResolvedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )

    new_txn_status = (
        PaymentTransactionStatus.success
        if payload.status == OrderStatus.paid
        else PaymentTransactionStatus.failed
    )

    pending_transaction = db.scalar(
        select(PaymentTransaction)
        .where(
            PaymentTransaction.related_type == PaymentRelatedType.order_payment,
            PaymentTransaction.related_id == order.id,
            PaymentTransaction.status == PaymentTransactionStatus.pending,
        )
        .order_by(PaymentTransaction.created_at.desc())
    )

    if pending_transaction is not None:
        _set_transaction_status(
            db,
            pending_transaction,
            new_txn_status,
        )

        if payload.status == OrderStatus.paid:
            create_final_invoice_for_order(
            db,
            order,
        )
        db.commit()
    if payload.status == OrderStatus.paid:
        send_notification(
            db,
            user=current_user,
            channel=NotificationChannel.sms,
            template_key="order_payment_success",
            message=(
                f"Your payment of {order.calculated_price:,.0f} Toman "
                f"for order #{str(order.id)[:8]} was successful."
            ),
            payload={
                "order_id": str(order.id),
                "amount": str(order.calculated_price),
            },
        )

    return order


@router.post(
    "/orders/{order_id}/verify-payment",
    response_model=OrderVerifyPaymentOut,
)
def verify_order_payment(
    order_id: uuid.UUID,
    payload: OrderVerifyPaymentIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderVerifyPaymentOut:
    """
    Verify a real payment server-to-server through the configured gateway.

    Each payment attempt is tied to its own gateway Authority.

    A failed old attempt must not fail the order if another payment attempt
    is still pending.
    """
    order = _get_owned_order_or_404(
        db,
        order_id,
        current_user.id,
    )

    if order.status == OrderStatus.paid:
        create_final_invoice_for_order(db, order)
        db.commit()
        return OrderVerifyPaymentOut(
            order=order,
            verified=True,
            message="Payment already verified.",
        )

    if order.status == OrderStatus.failed:
        return OrderVerifyPaymentOut(
            order=order,
            verified=False,
            message="Payment already marked as failed.",
        )

    if order.status != OrderStatus.pending_payment:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Order is not awaiting payment "
                f"(current status: {order.status.value})."
            ),
        )

    txn_record = get_payment_transaction_by_gateway_ref(
        db,
        PaymentRelatedType.order_payment,
        order.id,
        payload.authority,
    )

    if txn_record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "The provided Authority does not match this order's "
                "payment request."
            ),
        )

    if txn_record.status == PaymentTransactionStatus.success:
        db.refresh(order)

        if order.status == OrderStatus.paid:
            return OrderVerifyPaymentOut(
                order=order,
                verified=True,
                message="Payment already verified.",
            )

    if txn_record.status == PaymentTransactionStatus.failed:
        other_pending = _has_other_pending_transaction(
            db,
            order.id,
            txn_record.id,
        )

        if other_pending:
            return OrderVerifyPaymentOut(
                order=order,
                verified=False,
                message=(
                    "This payment attempt has already failed. "
                    "Another payment attempt is still pending."
                ),
            )

        return OrderVerifyPaymentOut(
            order=order,
            verified=False,
            message="This payment attempt has already failed.",
        )

    try:
        verified, message = get_payment_gateway().verify_payment(
            payload.authority,
            order.calculated_price,
        )
    except PaymentConfigError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to verify the payment. Please try again in a moment.",
        )

    if verified:
        try:
            order = resolve_order_payment(
                db,
                order,
                OrderStatus.paid,
            )
        except OrderAlreadyResolvedError:
            db.refresh(order)

            if order.status == OrderStatus.paid:
                _set_transaction_status(
                    db,
                    txn_record,
                    PaymentTransactionStatus.success,
                )
                create_final_invoice_for_order(db, order)
                db.commit()

                return OrderVerifyPaymentOut(
                    order=order,
                    verified=True,
                    message="Payment already processed.",
                )

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "The order was resolved by another payment attempt. "
                    f"Current status: {order.status.value}."
                ),
            )

        _set_transaction_status(
            db,
            txn_record,
            PaymentTransactionStatus.success,
        )
        create_final_invoice_for_order(
            db,
            order,
        )
        db.commit()
        send_notification(
            db,
            user=current_user,
            channel=NotificationChannel.sms,
            template_key="order_payment_success",
            message=(
                f"Your payment of {order.calculated_price:,.0f} Toman "
                f"for order #{str(order.id)[:8]} was successful."
            ),
            payload={
                "order_id": str(order.id),
                "amount": str(order.calculated_price),
            },
        )

        return OrderVerifyPaymentOut(
            order=order,
            verified=True,
            message=message,
        )

    _set_transaction_status(
        db,
        txn_record,
        PaymentTransactionStatus.failed,
    )

    if _has_other_pending_transaction(
        db,
        order.id,
        txn_record.id,
    ):
        db.refresh(order)

        return OrderVerifyPaymentOut(
            order=order,
            verified=False,
            message=message,
        )

    try:
        order = resolve_order_payment(
            db,
            order,
            OrderStatus.failed,
        )
    except OrderAlreadyResolvedError:
        db.refresh(order)

        return OrderVerifyPaymentOut(
            order=order,
            verified=order.status == OrderStatus.paid,
            message="Payment already processed.",
        )

    return OrderVerifyPaymentOut(
        order=order,
        verified=False,
        message=message,
    )
