"""
Helpers for recording/updating `payment_transactions` rows.

Called from `wallet` (deposits) and `purchase` (order payments) whenever
they actually talk to a payment gateway - kept here instead of duplicated
in each module, since this audit trail is explicitly shared across modules
per spec §6. There is no public "create a transaction" endpoint (see
spec §7) - rows only ever come from those two call sites.
"""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.transactions.models import PaymentRelatedType, PaymentTransaction, PaymentTransactionStatus


def get_payment_transaction(
    db: Session,
    related_type: PaymentRelatedType,
    related_id: uuid.UUID,
) -> PaymentTransaction | None:
    """
    Looks up the audit row for a given order/wallet-deposit attempt - the
    ONE place both `purchase/router.py`'s and `wallet/router.py`'s real
    payment-verify endpoints get the `gateway_ref` (Authority) that was
    actually issued for it, to check against whatever Authority the
    caller supplies. A mismatch means a forged/reused Authority is being
    used to try to resolve a payment it was never issued for.
    """
    return db.scalar(
        select(PaymentTransaction).where(
            PaymentTransaction.related_type == related_type,
            PaymentTransaction.related_id == related_id,
        )
    )


def record_payment_transaction(
    db: Session,
    *,
    user_id: uuid.UUID,
    related_type: PaymentRelatedType,
    related_id: uuid.UUID,
    amount: Decimal,
    gateway: str,
    gateway_ref: str,
) -> PaymentTransaction:
    txn = PaymentTransaction(
        user_id=user_id,
        related_type=related_type,
        related_id=related_id,
        amount=amount,
        gateway=gateway,
        gateway_ref=gateway_ref,
        status=PaymentTransactionStatus.pending,
    )
    db.add(txn)
    db.commit()
    db.refresh(txn)
    return txn


def resolve_payment_transaction(
    db: Session,
    related_type: PaymentRelatedType,
    related_id: uuid.UUID,
    new_status: PaymentTransactionStatus,
) -> PaymentTransaction | None:
    """Best-effort: updates the matching payment_transactions row's status, if one exists for this related object."""
    txn = db.scalar(
        select(PaymentTransaction).where(
            PaymentTransaction.related_type == related_type,
            PaymentTransaction.related_id == related_id,
        )
    )
    if txn is None:
        return None
    txn.status = new_status
    db.commit()
    db.refresh(txn)
    return txn



def get_payment_transaction_by_gateway_ref(
    db: Session,
    related_type: PaymentRelatedType,
    related_id: uuid.UUID,
    gateway_ref: str,
) -> PaymentTransaction | None:
    return db.scalar(
        select(PaymentTransaction).where(
            PaymentTransaction.related_type == related_type,
            PaymentTransaction.related_id == related_id,
            PaymentTransaction.gateway_ref == gateway_ref,
        )
    )
def has_pending_payment_transaction(
    db: Session,
    related_type: PaymentRelatedType,
    related_id: uuid.UUID,
) -> bool:
    return db.scalar(
        select(PaymentTransaction.id).where(
            PaymentTransaction.related_type == related_type,
            PaymentTransaction.related_id == related_id,
            PaymentTransaction.status == PaymentTransactionStatus.pending,
        ).limit(1)
    ) is not None