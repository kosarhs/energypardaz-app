"""
Aggregation logic behind the `dashboard` endpoints. Kept out of router.py so
it's plain, testable Python (no HTTP/FastAPI plumbing) - same pattern as
`purchase/pricing.py`.

"Savings" isn't given an exact formula anywhere in the spec (only named as
a KPI), so this file defines one explicit, documented rule rather than
inventing something opaque:

# فارسی: تعریف «صرفه‌جویی»
#
# چون نرخ ساعات پرمصرف (peak) بالاترین نرخ تعرفه زمان‌محور است، فرض پایه
# این است که اگر کاربر تمام مصرف خود را (کم‌مصرف + میان‌مصرف + پرمصرف) در
# نرخ پرمصرف پرداخت می‌کرد، هزینه او چقدر می‌شد. تفاوت بین این هزینه
# فرضی و هزینه واقعی‌ای که با تعرفه زمان‌محور پرداخت کرده، «صرفه‌جویی»
# او از مصرف هوشمندانه (خارج از ساعات پیک) است. نرخ پرمصرف واقعی همان
# لحظه خرید از pricing_breakdown هر سفارش خوانده می‌شود، نه از تنظیمات
# فعلی قیمت‌گذاری - چون نرخ‌ها ممکن است بعداً توسط ادمین تغییر کرده باشند
# و صرفه‌جویی تاریخی باید با نرخ همان زمان محاسبه شود.
#
# savings(order) = (total_kwh * that order's own peak rate) - calculated_price
#
# Only `paid` orders count - a draft/pending/cancelled order never cost the
# user anything, so it can't have "saved" them anything either.
"""

import uuid
from datetime import date, datetime, time, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.dashboard.schemas import ConsumptionHistoryPoint, PaymentHistoryPoint
from app.modules.purchase.models import Order, OrderStatus
from app.modules.tickets.models import Ticket, TicketStatus
from app.modules.transactions.models import PaymentTransaction, PaymentTransactionStatus
from app.modules.wallet.models import Wallet

TOMAN_QUANTIZE = Decimal("0.01")


def _order_savings(order: Order) -> Decimal:
    peak_rate = Decimal(str(order.pricing_breakdown["peak"]["rate"]))
    total_kwh = order.off_peak_kwh + order.mid_peak_kwh + order.peak_kwh
    baseline_price = (total_kwh * peak_rate).quantize(TOMAN_QUANTIZE, rounding=ROUND_HALF_UP)
    return baseline_price - order.calculated_price


def _month_start(d: date) -> datetime:
    return datetime.combine(d.replace(day=1), time.min, tzinfo=timezone.utc)


def get_wallet_balance(db: Session, user_id: uuid.UUID) -> Decimal:
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user_id))
    return wallet.balance if wallet is not None else Decimal("0")


def get_open_ticket_count(db: Session, user_id: uuid.UUID) -> int:
    return db.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(Ticket.user_id == user_id, Ticket.status != TicketStatus.closed)
    )


def get_monthly_savings(db: Session, user_id: uuid.UUID, today: date | None = None) -> Decimal:
    today = today or datetime.now(timezone.utc).date()
    since = _month_start(today)
    orders = db.scalars(
        select(Order).where(
            Order.user_id == user_id,
            Order.status == OrderStatus.paid,
            Order.paid_at.isnot(None),
            Order.paid_at >= since,
        )
    )
    return sum((_order_savings(o) for o in orders), Decimal("0"))


def get_cumulative_savings(db: Session, user_id: uuid.UUID) -> Decimal:
    orders = db.scalars(
        select(Order).where(
            Order.user_id == user_id,
            Order.status == OrderStatus.paid,
            Order.paid_at.isnot(None),
        )
    )
    return sum((_order_savings(o) for o in orders), Decimal("0"))


def _last_n_month_periods(n: int, today: date) -> list[str]:
    """E.g. n=3, today in 2026-07 -> ["2026-05", "2026-06", "2026-07"] (oldest first)."""
    periods = []
    y, m = today.year, today.month
    for i in range(n - 1, -1, -1):
        mm = m - i
        yy = y
        while mm <= 0:
            mm += 12
            yy -= 1
        periods.append(f"{yy:04d}-{mm:02d}")
    return periods


def get_consumption_history(
    db: Session, user_id: uuid.UUID, months: int, today: date | None = None
) -> list[ConsumptionHistoryPoint]:
    today = today or datetime.now(timezone.utc).date()
    periods = _last_n_month_periods(months, today)
    earliest = _month_start(date(int(periods[0][:4]), int(periods[0][5:7]), 1))

    rows = db.execute(
        select(
            func.to_char(Order.paid_at, "YYYY-MM").label("period"),
            func.coalesce(func.sum(Order.off_peak_kwh), 0).label("off_peak_kwh"),
            func.coalesce(func.sum(Order.mid_peak_kwh), 0).label("mid_peak_kwh"),
            func.coalesce(func.sum(Order.peak_kwh), 0).label("peak_kwh"),
        )
        .where(
            Order.user_id == user_id,
            Order.status == OrderStatus.paid,
            Order.paid_at.isnot(None),
            Order.paid_at >= earliest,
        )
        .group_by("period")
    ).all()
    by_period = {row.period: row for row in rows}

    result: list[ConsumptionHistoryPoint] = []
    for period in periods:
        row = by_period.get(period)
        off_peak = Decimal(row.off_peak_kwh) if row else Decimal("0")
        mid_peak = Decimal(row.mid_peak_kwh) if row else Decimal("0")
        peak = Decimal(row.peak_kwh) if row else Decimal("0")
        result.append(
            ConsumptionHistoryPoint(
                period=period,
                off_peak_kwh=off_peak,
                mid_peak_kwh=mid_peak,
                peak_kwh=peak,
                total_kwh=off_peak + mid_peak + peak,
            )
        )
    return result


def get_payment_history(
    db: Session, user_id: uuid.UUID, months: int, today: date | None = None
) -> list[PaymentHistoryPoint]:
    """
    Uses `payment_transactions` (the real payment-gateway ledger - covers
    both wallet top-ups and order payments), not `orders.calculated_price`,
    since that's the actual money-movement source of truth. Only `success`
    transactions count - `pending`/`failed` attempts never moved real money.
    """
    today = today or datetime.now(timezone.utc).date()
    periods = _last_n_month_periods(months, today)
    earliest = _month_start(date(int(periods[0][:4]), int(periods[0][5:7]), 1))

    rows = db.execute(
        select(
            func.to_char(PaymentTransaction.created_at, "YYYY-MM").label("period"),
            func.coalesce(func.sum(PaymentTransaction.amount), 0).label("total_amount"),
        )
        .where(
            PaymentTransaction.user_id == user_id,
            PaymentTransaction.status == PaymentTransactionStatus.success,
            PaymentTransaction.created_at >= earliest,
        )
        .group_by("period")
    ).all()
    by_period = {row.period: row.total_amount for row in rows}

    return [
        PaymentHistoryPoint(period=period, total_amount=Decimal(by_period.get(period, 0)))
        for period in periods
    ]
