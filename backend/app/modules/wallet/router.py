"""
Wallet endpoints - spec §7 ("Wallet").

`POST /wallet/transactions/{id}/verify-payment` is the REAL post-payment
path (called by the frontend's `/payment/callback` page once Zarinpal
redirects back), while `POST /wallet/transactions/{id}/mock-callback`
remains for local dev/testing without a real gateway round trip - both
funnel through the same `resolve_transaction` service function, so the
balance rules themselves only ever live in one place.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import block_mock_payment_endpoint, get_current_user
from app.db.session import get_db
from app.modules.integrations.payment_gateway import get_payment_gateway
from app.modules.integrations.payment_gateway.zarinpal import PaymentConfigError, PaymentGatewayError
from app.modules.notifications.models import NotificationChannel
from app.modules.notifications.service import send_notification
from app.modules.transactions.models import PaymentRelatedType, PaymentTransactionStatus
from app.modules.transactions.service import get_payment_transaction, record_payment_transaction, resolve_payment_transaction
from app.modules.users.models import User
from app.modules.wallet.models import Wallet, WalletTransaction, WalletTransactionStatus, WalletTransactionType
from app.modules.wallet.schemas import (
    DepositIn,
    DepositOut,
    MockCallbackIn,
    MockCallbackOut,
    VerifyDepositIn,
    VerifyDepositOut,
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
    Creates a `pending` transaction and asks the active payment gateway
    (real Zarinpal, or the mock in local dev/tests - see
    integrations/payment_gateway) for a redirect URL. The frontend sends
    the user's browser there; once Zarinpal redirects back, the frontend's
    `/payment/callback` page calls `POST .../verify-payment` to actually
    resolve it (or `.../mock-callback` for local testing without a real
    gateway round trip). Also records a matching `payment_transactions`
    audit row (spec §6) - see `transactions/service.py`.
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
    _blocked: None = Depends(block_mock_payment_endpoint),
) -> MockCallbackOut:
    """
    DEV/TEST ONLY: stands in for the real payment gateway's webhook - lets
    you manually resolve one of YOUR OWN pending deposit/withdrawal
    transactions to `success` or `failed` by hand, without a real Zarinpal
    round trip. Automatically disabled (404) once a real gateway is
    configured or in production - see `block_mock_payment_endpoint` -
    since letting an authenticated user resolve their OWN payment without
    ever actually paying would otherwise be a real fraud vector.
    Withdrawal admin-approval (`POST /admin/wallet-withdrawals/{id}/approve`)
    is the REAL resolution path for withdrawals in production; for a REAL
    deposit payment, use `POST /transactions/{id}/verify-payment` instead
    (called by the frontend's `/payment/callback` page after Zarinpal
    redirects back).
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


@router.post("/transactions/{transaction_id}/verify-payment", response_model=VerifyDepositOut)
def verify_deposit_payment(
    transaction_id: uuid.UUID,
    payload: VerifyDepositIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VerifyDepositOut:
    """
    Called by our OWN frontend's `/payment/callback` landing page once
    Zarinpal redirects the user's browser back - never by Zarinpal itself
    (it can only redirect a browser, it can't call our API). Confirms the
    payment server-to-server via the gateway's `verify_payment()` - NOT the
    browser's own `Authority`/`Status` query params, which a forged
    redirect could fake - before ever crediting the wallet.

    Idempotent: if this transaction was already resolved (e.g. the user
    refreshes the callback page, or Zarinpal's redirect fires twice), this
    returns the existing outcome without calling the gateway again or
    double-crediting the balance.
    """
    wallet = get_or_create_wallet(db, current_user.id)
    txn = _get_owned_transaction_or_404(db, wallet, transaction_id)

    if txn.type != WalletTransactionType.deposit:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only deposits go through the payment gateway.")

    if txn.status != WalletTransactionStatus.pending:
        return VerifyDepositOut(
            transaction=txn,
            wallet=wallet,
            verified=txn.status == WalletTransactionStatus.success,
            message="Payment already verified." if txn.status == WalletTransactionStatus.success else "Payment already marked as failed.",
        )

    txn_record = get_payment_transaction(db, PaymentRelatedType.wallet_topup, txn.id)
    if txn_record is None or txn_record.gateway_ref != payload.authority:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The provided Authority does not match this deposit's payment request.",
        )

    try:
        verified, message = get_payment_gateway().verify_payment(payload.authority, txn.amount)
    except PaymentConfigError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to verify the payment. Please try again in a moment.",
        )

    new_status = WalletTransactionStatus.success if verified else WalletTransactionStatus.failed
    try:
        txn = resolve_transaction(db, wallet, txn, new_status)
    except TransactionAlreadyResolvedError:
        # Lost a race with a concurrent verify call for the same
        # transaction - report whichever outcome actually landed.
        db.refresh(txn)
        db.refresh(wallet)
        return VerifyDepositOut(
            transaction=txn,
            wallet=wallet,
            verified=txn.status == WalletTransactionStatus.success,
            message="Payment already processed.",
        )

    resolve_payment_transaction(
        db,
        PaymentRelatedType.wallet_topup,
        txn.id,
        PaymentTransactionStatus.success if verified else PaymentTransactionStatus.failed,
    )

    if verified:
        send_notification(
            db,
            user=current_user,
            channel=NotificationChannel.sms,
            template_key="wallet_deposit_success",
            message=f"Your wallet deposit of {txn.amount:,.0f} Toman was successful.",
            payload={"transaction_id": str(txn.id), "amount": str(txn.amount)},
        )

    return VerifyDepositOut(transaction=txn, wallet=wallet, verified=verified, message=message)
