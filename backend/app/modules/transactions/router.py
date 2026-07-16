"""
Transactions endpoint - spec §7 ("Transactions") and §8 behavior notes
("every success/failure logged with gateway reference, searchable/
exportable"). Read-only and scoped to the caller's own records: rows are
created by `wallet`/`purchase` whenever they actually talk to a payment
gateway (see transactions/service.py) - there is no public "create a
transaction" endpoint.
"""

from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.transactions.models import PaymentTransaction, PaymentTransactionStatus
from app.modules.transactions.schemas import PaymentTransactionOut
from app.modules.users.models import User

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=list[PaymentTransactionOut])
def list_my_transactions(
    status_filter: PaymentTransactionStatus | None = Query(default=None, alias="status"),
    gateway: str | None = Query(default=None, description="Exact gateway name, e.g. 'mock'."),
    date_from: date | None = Query(default=None, description="Only transactions created on/after this date (UTC)."),
    date_to: date | None = Query(default=None, description="Only transactions created on/before this date (UTC)."),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PaymentTransaction]:
    stmt = select(PaymentTransaction).where(PaymentTransaction.user_id == current_user.id)

    if status_filter is not None:
        stmt = stmt.where(PaymentTransaction.status == status_filter)
    if gateway is not None:
        stmt = stmt.where(PaymentTransaction.gateway == gateway)
    if date_from is not None:
        stmt = stmt.where(PaymentTransaction.created_at >= datetime.combine(date_from, time.min, tzinfo=timezone.utc))
    if date_to is not None:
        stmt = stmt.where(PaymentTransaction.created_at <= datetime.combine(date_to, time.max, tzinfo=timezone.utc))

    stmt = stmt.order_by(PaymentTransaction.created_at.desc())
    return list(db.scalars(stmt))
