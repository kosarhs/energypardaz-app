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


class OrderAlreadyResolvedError(ValueError):
    """Raised when trying to resolve an order that isn't `pending_payment` anymore."""


def resolve_order_payment(db: Session, order: Order, new_status: OrderStatus) -> Order:
    """
    Applies a `pending_payment` order's outcome. Only ever called from
    `pending_payment` - the caller must check first, or catch this, if two
    resolutions race (e.g. a duplicate/replayed callback) so an order can
    never be marked paid twice or flip from paid back to failed.
    """
    if order.status == OrderStatus.cancelled and new_status == OrderStatus.paid:
        # User cancelled in our UI, then the gateway still confirmed money
        # moved - honour the server-to-server verify so we do not drop a
        # real payment.
        order.status = new_status
        order.paid_at = datetime.now(timezone.utc)
        db.add(order)
        db.commit()
        db.refresh(order)
        return order

    if order.status != OrderStatus.pending_payment:
        raise OrderAlreadyResolvedError(f"Order already resolved (status: {order.status.value}).")

    order.status = new_status
    if new_status == OrderStatus.paid:
        order.paid_at = datetime.now(timezone.utc)
    db.add(order)
    db.commit()
    db.refresh(order)
    return order
