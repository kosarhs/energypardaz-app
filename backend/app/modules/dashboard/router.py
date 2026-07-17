"""
Dashboard endpoints - spec §7 ("Dashboard") and §8 behavior notes. Every
endpoint here is read-only and scoped to the caller's own data - see
service.py for how each number/series is actually computed.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.dashboard.schemas import ConsumptionHistoryPoint, DashboardSummaryOut, PaymentHistoryPoint
from app.modules.dashboard.service import (
    get_consumption_history,
    get_cumulative_savings,
    get_monthly_savings,
    get_open_ticket_count,
    get_payment_history,
    get_wallet_balance,
)
from app.modules.users.models import User

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryOut)
def dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryOut:
    return DashboardSummaryOut(
        monthly_savings=get_monthly_savings(db, current_user.id),
        cumulative_savings=get_cumulative_savings(db, current_user.id),
        wallet_balance=get_wallet_balance(db, current_user.id),
        open_ticket_count=get_open_ticket_count(db, current_user.id),
    )


@router.get("/consumption-history", response_model=list[ConsumptionHistoryPoint])
def dashboard_consumption_history(
    months: int = Query(default=6, ge=1, le=24, description="How many trailing calendar months to return."),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConsumptionHistoryPoint]:
    return get_consumption_history(db, current_user.id, months)


@router.get("/payment-history", response_model=list[PaymentHistoryPoint])
def dashboard_payment_history(
    months: int = Query(default=6, ge=1, le=24, description="How many trailing calendar months to return."),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PaymentHistoryPoint]:
    return get_payment_history(db, current_user.id, months)
