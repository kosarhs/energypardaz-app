"""
Wallet balance/transaction state machine - spec §6 ("wallets",
"wallet_transactions") and §8 ("deposit only through the payment
gateway").

Kept separate from router.py so the balance-mutation rules are in one
place, easy to reason about and unit test without any HTTP/FastAPI
plumbing:

- Deposits only touch `wallet.balance` once a transaction is resolved to
  `success` - the money isn't real until the (mock, for now) gateway
  confirms it.
- Withdrawals reserve (deduct) the amount immediately when requested, so
  a user can't request several withdrawals that together exceed their
  balance while they're still pending. A `failed` withdrawal refunds the
  reserved amount back; a `success` one needs no further balance change
  (it was already deducted at request time).
"""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.wallet.models import Wallet, WalletTransaction, WalletTransactionStatus, WalletTransactionType


class InsufficientBalanceError(ValueError):
    """Raised when a withdrawal is requested for more than the wallet's current balance."""


class TransactionAlreadyResolvedError(ValueError):
    """Raised when trying to resolve a transaction that isn't `pending` anymore."""


def get_or_create_wallet(db: Session, user_id: uuid.UUID) -> Wallet:
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user_id))
    if wallet is None:
        wallet = Wallet(user_id=user_id, balance=Decimal("0"))
        db.add(wallet)
        db.commit()
        db.refresh(wallet)
    return wallet


def start_deposit(db: Session, wallet: Wallet, amount: Decimal, gateway_ref: str | None = None) -> WalletTransaction:
    txn = WalletTransaction(
        wallet_id=wallet.id,
        type=WalletTransactionType.deposit,
        amount=amount,
        status=WalletTransactionStatus.pending,
        gateway_ref=gateway_ref,
    )
    db.add(txn)
    db.commit()
    db.refresh(txn)
    return txn


def start_withdraw(db: Session, wallet: Wallet, amount: Decimal) -> WalletTransaction:
    if amount > wallet.balance:
        raise InsufficientBalanceError("Withdrawal amount exceeds available wallet balance.")

    wallet.balance = wallet.balance - amount
    txn = WalletTransaction(
        wallet_id=wallet.id,
        type=WalletTransactionType.withdraw,
        amount=amount,
        status=WalletTransactionStatus.pending,
    )
    db.add(wallet)
    db.add(txn)
    db.commit()
    db.refresh(wallet)
    db.refresh(txn)
    return txn


def resolve_transaction(
    db: Session,
    wallet: Wallet,
    txn: WalletTransaction,
    new_status: WalletTransactionStatus,
) -> WalletTransaction:
    """
    Applies the balance effect of a pending transaction being resolved.
    This is the one function a real payment gateway webhook would call
    later instead of the mock-callback endpoint - the balance rules don't
    change either way.
    """
    if txn.status != WalletTransactionStatus.pending:
        raise TransactionAlreadyResolvedError(f"Transaction already resolved (status: {txn.status.value}).")

    if txn.type == WalletTransactionType.deposit and new_status == WalletTransactionStatus.success:
        wallet.balance = wallet.balance + txn.amount
    elif txn.type == WalletTransactionType.withdraw and new_status == WalletTransactionStatus.failed:
        wallet.balance = wallet.balance + txn.amount  # refund the amount reserved at request time

    txn.status = new_status
    db.add(wallet)
    db.add(txn)
    db.commit()
    db.refresh(wallet)
    db.refresh(txn)
    return txn
