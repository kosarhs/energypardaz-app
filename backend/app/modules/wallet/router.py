"""
Wallet endpoints - spec §7 ("Wallet").

Deposits/withdrawals use `MockPaymentGateway` for now (see
integrations/payment_gateway) - no real gateway webhook exists yet, so
`POST /wallet/transactions/{id}/mock-callback` stands in for it during
development. Swapping in a real gateway later only means adding a real
webhook route that calls the same `resolve_transaction` service function -
the balance rules themselves never need to change.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.integrations.payment_gateway import get_payment_gateway
from app.modules.integrations.payment_gateway.zarinpal import PaymentConfigError, PaymentGatewayError
from app.modules.notifications.models import NotificationChannel
from app.modules.notifications.service import send_notification
from app.modules.transactions.models import PaymentRelatedType, PaymentTransactionStatus
from app.modules.transactions.service import record_payment_transaction, resolve_payment_transaction
from app.modules.users.models import User
from app.modules.wallet.models import Wallet, WalletTransaction, WalletTransactionStatus, WalletTransactionType
from app.modules.wallet.schemas import (
    DepositIn,
    DepositOut,
    MockCallbackIn,
    MockCallbackOut,
    WalletOut,
    WalletTransactionOut,
    WithdrawIn,
    WithdrawOut,
)
from app.modules.wallet.service import (
    InsufficientBalanceError,
    TransactionAlreadyResolvedError,
    get_or_create_wallet,
    resolve_transaction,
    start_deposit,
    start_withdraw,
)

router = APIRouter(prefix="/wallet", tags=["wallet"])


def _get_owned_transaction_or_404(db: Session, wallet: Wallet, transaction_id: uuid.UUID) -> WalletTransaction:
    txn = db.scalar(
        select(WalletTransaction).where(
            WalletTransaction.id == transaction_id, WalletTransaction.wallet_id == wallet.id
        )
    )
    if txn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet transaction not found.")
    return txn


@router.get("", response_model=WalletOut)
def get_my_wallet(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Wallet:
    return get_or_create_wallet(db, current_user.id)


@router.get("/transactions", response_model=list[WalletTransactionOut])
def list_my_transactions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WalletTransaction]:
    wallet = get_or_create_wallet(db, current_user.id)
    return list(
        db.scalars(
            select(WalletTransaction)
            .where(WalletTransaction.wallet_id == wallet.id)
            .order_by(WalletTransaction.created_at.desc())
        )
    )


@router.post("/deposit", response_model=DepositOut, status_code=status.HTTP_201_CREATED)
def deposit(
    payload: DepositIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DepositOut:
    """
    No real payment gateway is connected yet (spec §13 checklist) - this
    creates a `pending` transaction and hands back a fake redirect URL,
    exactly like the `purchase` module's pay stub. Resolve it with
    `POST /wallet/transactions/{id}/mock-callback` for now. Also records a
    matching `payment_transactions` audit row (spec §6) - see
    `transactions/service.py`.
    """
    wallet = get_or_create_wallet(db, current_user.id)
    txn = start_deposit(db, wallet, payload.amount)

    gateway = get_payment_gateway()
    try:
        redirect_url, gateway_ref = gateway.create_payment_redirect(
            txn.id,
            txn.amount,
            callback_path=f"/payment/callback?kind=wallet_topup&ref={txn.id}",
            description=f"Wallet top-up - {txn.amount:,.0f} Toman",
        )
    except (PaymentGatewayError, PaymentConfigError):
        # The gateway already logged the specific reason (invalid merchant
        # ID, network error, gateway-reported rejection, ...) - the caller
        # only ever sees one generic message, same pattern as
        # auth/router.py's SmsSendError handling for OTP sending.
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to start the payment. Please try again in a moment.",
        )
    txn.gateway_ref = gateway_ref
    db.commit()
    db.refresh(txn)

    record_payment_transaction(
        db,
        user_id=current_user.id,
        related_type=PaymentRelatedType.wallet_topup,
        related_id=txn.id,
        amount=txn.amount,
        gateway=gateway.name,
        gateway_ref=gateway_ref,
    )

    return DepositOut(transaction=WalletTransactionOut.model_validate(txn), redirect_url=redirect_url)


@router.post("/withdraw", response_model=WithdrawOut, status_code=status.HTTP_201_CREATED)
def withdraw(
    payload: WithdrawIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WithdrawOut:
    """
    Creates a `pending` withdrawal and immediately reserves (deducts) the
    amount from the balance. Admin-approval-above-threshold isn't built
    yet (that's the Admin module) - for now every withdrawal just waits on
    `POST /wallet/transactions/{id}/mock-callback`.
    """
    wallet = get_or_create_wallet(db, current_user.id)
    try:
        txn = start_withdraw(db, wallet, payload.amount)
    except InsufficientBalanceError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return WithdrawOut(
        transaction=WalletTransactionOut.model_validate(txn),
        message="Withdrawal request created and is pending confirmation.",
    )


@router.post("/transactions/{transaction_id}/mock-callback", response_model=MockCallbackOut)
def mock_transaction_callback(
    transaction_id: uuid.UUID,
    payload: MockCallbackIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MockCallbackOut:
    """
    DEV/TEST ONLY: stands in for the real payment gateway's webhook, which
    doesn't exist yet. Lets you manually resolve one of YOUR OWN pending
    deposit/withdrawal transactions to `success` or `failed`, so you can
    test the full wallet flow before a real gateway is connected.
    """
    wallet = get_or_create_wallet(db, current_user.id)
    txn = _get_owned_transaction_or_404(db, wallet, transaction_id)

    try:
        txn = resolve_transaction(db, wallet, txn, payload.status)
    except TransactionAlreadyResolvedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    # Withdrawals never get a payment_transactions row (see transactions/
    # models.py docstring) - only deposits (wallet_topup) have one to resolve.
    if txn.type == WalletTransactionType.deposit:
        resolve_payment_transaction(
            db,
            PaymentRelatedType.wallet_topup,
            txn.id,
            PaymentTransactionStatus(payload.status.value),
        )
        if payload.status == WalletTransactionStatus.success:
            send_notification(
                db,
                user=current_user,
                channel=NotificationChannel.sms,
                template_key="wallet_deposit_success",
                message=f"Your wallet deposit of {txn.amount:,.0f} Toman was successful.",
                payload={"transaction_id": str(txn.id), "amount": str(txn.amount)},
            )

    return MockCallbackOut(
        transaction=WalletTransactionOut.model_validate(txn),
        wallet=WalletOut.model_validate(wallet),
    )
