"""
Aggregation logic for `GET /admin/reports/sales` and `/support` - spec §7
and §8 ("periodic sales/revenue, aggregate consumption, support
performance"). Pulled out of router.py so the JSON endpoints and the
Excel/PDF export endpoints (export.py) compute from exactly the same
numbers - a report and its export should never be able to disagree.
"""

import uuid
from datetime import date, datetime, time, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.admin.schemas import (
    ConsumptionTotals,
    ReportPeriod,
    SalesReportOut,
    SupportDepartmentBreakdown,
    SupportReportOut,
)
from app.modules.departments.models import Department
from app.modules.purchase.models import Order, OrderStatus
from app.modules.tickets.models import Ticket, TicketStatus


def day_start(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=timezone.utc)


def day_end(d: date) -> datetime:
    return datetime.combine(d, time.max, tzinfo=timezone.utc)


def compute_sales_report(db: Session, date_from: date | None, date_to: date | None) -> SalesReportOut:
    stmt = select(
        func.count(Order.id),
        func.sum(Order.calculated_price),
        func.sum(Order.off_peak_kwh),
        func.sum(Order.mid_peak_kwh),
        func.sum(Order.peak_kwh),
    ).where(Order.status == OrderStatus.paid)
    if date_from is not None:
        stmt = stmt.where(Order.paid_at >= day_start(date_from))
    if date_to is not None:
        stmt = stmt.where(Order.paid_at <= day_end(date_to))

    count, revenue, off_sum, mid_sum, peak_sum = db.execute(stmt).one()
    count = count or 0
    revenue = revenue if revenue is not None else Decimal("0")
    off_sum = off_sum if off_sum is not None else Decimal("0")
    mid_sum = mid_sum if mid_sum is not None else Decimal("0")
    peak_sum = peak_sum if peak_sum is not None else Decimal("0")

    average = (revenue / count).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if count else Decimal("0")

    return SalesReportOut(
        period=ReportPeriod(date_from=date_from, date_to=date_to),
        paid_order_count=count,
        total_revenue=revenue,
        average_order_value=average,
        consumption=ConsumptionTotals(
            off_peak_kwh=off_sum,
            mid_peak_kwh=mid_sum,
            peak_kwh=peak_sum,
            total_kwh=off_sum + mid_sum + peak_sum,
        ),
    )


def compute_support_report(db: Session, date_from: date | None, date_to: date | None) -> SupportReportOut:
    stmt = select(Ticket)
    if date_from is not None:
        stmt = stmt.where(Ticket.created_at >= day_start(date_from))
    if date_to is not None:
        stmt = stmt.where(Ticket.created_at <= day_end(date_to))
    tickets = list(db.scalars(stmt))

    now = datetime.now(timezone.utc)
    total = len(tickets)
    closed = [t for t in tickets if t.status == TicketStatus.closed]
    open_count = total - len(closed)
    overdue = sum(
        1 for t in tickets if t.sla_due_at is not None and t.status != TicketStatus.closed and t.sla_due_at < now
    )

    resolution_hours = [(t.closed_at - t.created_at).total_seconds() / 3600 for t in closed if t.closed_at is not None]
    average_resolution_hours = sum(resolution_hours) / len(resolution_hours) if resolution_hours else None

    dept_counts: dict[uuid.UUID | None, int] = {}
    for t in tickets:
        dept_counts[t.department_id] = dept_counts.get(t.department_id, 0) + 1
    dept_names = {d.id: d.name for d in db.scalars(select(Department))}
    by_department = [
        SupportDepartmentBreakdown(
            department_id=dept_id,
            department_name=dept_names.get(dept_id, "Unassigned") if dept_id else "Unassigned",
            ticket_count=ticket_count,
        )
        for dept_id, ticket_count in sorted(dept_counts.items(), key=lambda kv: -kv[1])
    ]

    return SupportReportOut(
        period=ReportPeriod(date_from=date_from, date_to=date_to),
        total_tickets=total,
        open_tickets=open_count,
        closed_tickets=len(closed),
        overdue_tickets=overdue,
        average_resolution_hours=average_resolution_hours,
        by_department=by_department,
    )
