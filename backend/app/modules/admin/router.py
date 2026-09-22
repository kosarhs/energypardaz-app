from uuid import UUID
"""
Admin endpoints - spec §7 ("Admin") and §8 ("Admin Panel").

RBAC follows spec §10's role table literally (tightened from an earlier
version of this module that treated `dept_admin`/`super_admin` as
equivalent everywhere):

- `super_admin` - "full access: users, roles, pricing config, all
  reports": unrestricted on every endpoint in this module.
- `dept_admin` - "manage tickets + agents within their department": can
  read `departments` (needed to label tickets) and can view/manage
  `tickets`, but ONLY tickets already in (or unassigned into) their own
  `department_id` - see `_require_ticket_department_access` below. No
  access to user management, department CRUD, finance, pricing_config,
  audit logs, or the sales report. DOES get the support report/export
  (spec §8: "per-department performance report").
- `support_agent` - "view/respond to tickets assigned to their
  department": same department-scoped ticket visibility as `dept_admin`
  on `GET /admin/tickets`, but the mutating `PATCH /admin/tickets/{id}`
  is `dept_admin`/`super_admin`-only ("manage" vs. "view/respond") -
  agents reply via the regular `POST /tickets/{id}/messages` endpoint
  instead (tickets/router.py already allows any staff role there). No
  access to anything else in this module.
- Every other role (`customer`, `org_staff`, `org_approver`): 403 on all
  of the above, per the frontend/backend split in §10.

Covers: user management (incl. department/agent assignment, super_admin
only), department CRUD (super_admin only) + read (any staff role), ticket
oversight (view/reassign/SLA, department-scoped for dept_admin, view-only
for support_agent, unrestricted for super_admin), admin-wide transaction
viewing, wallet withdrawal approve/reject, pricing_config edits (all
super_admin only - finance/pricing aren't in `dept_admin`'s §10 grant),
sales report (super_admin only) + support report (dept_admin too),
Excel/PDF export for both, a read-only system settings summary (active
SMS/payment provider, feature-flag modes - super_admin only, see
`SystemSettingsOut`'s docstring for why it's GET-only), and an audit trail
of every mutating action above (`record_audit_log`, called at the end of
every handler that changes something; audit log READING is super_admin
only). NOT built here: content/FAQ management and notification templates.
"""

import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings as app_settings
from app.core.deps import require_role
from app.core.security import hash_password
from app.db.session import get_db
from app.modules.admin.audit import record_audit_log
from app.modules.admin.export import (
    sales_report_to_pdf,
    sales_report_to_xlsx,
    support_report_to_pdf,
    support_report_to_xlsx,
)
from app.modules.admin.models import AuditLog
from app.modules.admin.reports import compute_sales_report, compute_support_report, day_end, day_start
from app.modules.admin.schemas import (
    AdminCreditRequestApproveIn,
    AdminCreditRequestActionOut,
    AdminCreditRequestDetailOut,
    AdminCreditRequestOut,
    AdminCustomerCreditOut,
    AdminCustomerCreditRequestOut,
    AdminCustomerCreditDebtOut,
    AdminCustomerCreditUpdateIn,
    AdminPaymentTransactionOut,
    AdminTicketOut,
    AdminTicketUpdateIn,
    AdminUserOut,
    AdminOrderOut,
    AdminUserUpdateIn,
    AdminWalletWithdrawalOut,
    AuditLogOut,
    CustomerOverviewOut,
    CustomerProfileOut,
    CustomerSummaryOut,
    DepartmentCreateIn,
    DepartmentOut,
    DepartmentUpdateIn,
    PricingConfigItemOut,
    PricingConfigUpdateIn,
    SalesReportOut,
    SupportReportOut,
    SystemSettingsOut,
 )
from app.modules.bills.models import Bill
from app.modules.bills.schemas import BillOut
from app.modules.dashboard.schemas import ConsumptionHistoryPoint
from app.modules.dashboard.service import (
    get_consumption_history,
    get_cumulative_savings,
    get_monthly_savings,
    get_open_ticket_count,
    get_wallet_balance,
)
from app.modules.invoices.models import Invoice
from app.modules.invoices.schemas import InvoiceOut
from app.modules.purchase.models import CreditAccount, CreditDebt, CreditDebtStatus, CreditRequest, CreditRequestStatus, Order
from app.modules.purchase.schemas import OrderOut
from app.modules.wallet.schemas import WalletOut, WalletTransactionOut
from app.modules.wallet.service import get_or_create_wallet
from app.modules.departments.models import Department
from app.modules.notifications.models import NotificationChannel
from app.modules.notifications.service import send_notification
from app.modules.purchase.models import PricingConfig
from app.modules.tickets.models import Ticket, TicketStatus
from app.modules.tickets.service import apply_status_transition, notify_ticket_status_change_if_changed
from app.modules.transactions.models import PaymentTransaction, PaymentTransactionStatus
from app.modules.users.models import User, UserRole
from app.modules.wallet.models import Wallet, WalletTransaction, WalletTransactionStatus, WalletTransactionType
from app.modules.wallet.service import TransactionAlreadyResolvedError, resolve_transaction

router = APIRouter(prefix="/admin", tags=["admin"])

SUPER_ADMIN_ONLY = (UserRole.super_admin,)
# Customer 360: dept_admin sees their own-department customers; super_admin sees all.
CUSTOMER_360_ROLES = (UserRole.dept_admin, UserRole.super_admin)
# `dept_admin` keeps the support (not sales) report per spec §8's
# "per-department performance report" note - see module docstring.
ADMIN_ROLES = (UserRole.dept_admin, UserRole.super_admin)
# Everyone who's allowed to READ ticket/department data as staff, even
# though `support_agent` can't mutate tickets and neither support_agent
# nor dept_admin can mutate departments - see per-endpoint role checks.
STAFF_ROLES = (UserRole.support_agent, UserRole.dept_admin, UserRole.super_admin)
STAFF_ROLES_FOR_DEPARTMENT = (UserRole.support_agent, UserRole.dept_admin)
# Roles that may have department_id set on their User record:
#   - support_agent / dept_admin: "works in this department" (staff assignment)
#   - customer:                   "owned by this department" (Customer 360 ownership)
# org_staff, org_approver, super_admin deliberately excluded.
DEPARTMENT_ELIGIBLE_ROLES = (*STAFF_ROLES_FOR_DEPARTMENT, UserRole.customer)
KNOWN_RATE_KEYS = {"rate_off_peak", "rate_mid_peak", "rate_peak", "rate_green", "rate_uninterruptible"}


def _require_ticket_department_access(current_admin: User, ticket: Ticket, target_department_id: uuid.UUID | None = None) -> None:
    """
    `super_admin` is unrestricted. `dept_admin`/`support_agent` may only
    touch a ticket that's already unassigned or already in their own
    department - spec §10 ("... within their department") - and, when
    reassigning (`target_department_id` given), may only assign INTO
    their own department (moving a ticket to a DIFFERENT department is a
    cross-department transfer, which stays `super_admin`-only).
    """
    if current_admin.role == UserRole.super_admin:
        return
    if current_admin.department_id is None or ticket.department_id not in (None, current_admin.department_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="You can only access tickets in your own department."
        )
    if target_department_id is not None and target_department_id != current_admin.department_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="You can only assign tickets to your own department."
        )


_day_start = day_start  # local alias - kept short since used throughout this file
_day_end = day_end


# ---------------------------------------------------------------------------
# Users - spec §7 "GET/PATCH /admin/users", §8 "view/edit/suspend ...
# password reset" + "assign agents [to departments]". No DELETE endpoint
# per spec's own §7 list - "suspend" (is_active=false) is the supported
# way to disable an account.
# ---------------------------------------------------------------------------


@router.get("/users", response_model=list[AdminUserOut])
def list_users(
    role: UserRole | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    search: str | None = Query(default=None, description="Case-insensitive partial match on phone number, username, or full name."),
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> list[User]:
    stmt = select(User)
    if role is not None:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(
            User.phone_number.ilike(pattern) | User.username.ilike(pattern) | User.full_name.ilike(pattern)
        )
    stmt = stmt.order_by(User.created_at.desc())
    return list(db.scalars(stmt))


@router.get("/users/{user_id}/activity", response_model=list[AuditLogOut])
def get_user_activity(
    user_id: uuid.UUID,
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    """
    "Activity history" (§8) - covers BOTH readings of that phrase, since
    which one is useful depends on the account:
    - Every audit-logged action taken ON this account (edits, suspensions,
      role/department changes, password resets) - the only non-empty
      reading for a regular customer, who never performs admin actions.
    - Every audit-logged action this account's OWNER performed, for
      `support_agent`/`dept_admin`/`super_admin` accounts that do act as
      admins themselves - so this endpoint doubles as "what has this
      staff member done" when looking up one of them instead of a
      customer.
    Merged into one most-recent-first feed rather than two separate
    endpoints, since a caller almost always wants "everything about this
    account" in one place; `actor_user_id`/`entity_id` on each row still
    tell you which of the two it was.
    """
    if db.get(User, user_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    stmt = (
        select(AuditLog)
        .where(
            ((AuditLog.entity_type == "user") & (AuditLog.entity_id == user_id))
            | (AuditLog.actor_user_id == user_id)
        )
        .order_by(AuditLog.created_at.desc())
    )
    return list(db.scalars(stmt))


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdateIn,
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    changes: dict[str, dict[str, object]] = {}

    if payload.role is not None:
        if payload.role != user.role:
            changes["role"] = {"old": user.role.value, "new": payload.role.value}
            user.role = payload.role

    if payload.full_name is not None and payload.full_name != user.full_name:
        changes["full_name"] = {"old": user.full_name, "new": payload.full_name}
        user.full_name = payload.full_name
    if payload.company_name is not None and payload.company_name != user.company_name:
        changes["company_name"] = {"old": user.company_name, "new": payload.company_name}
        user.company_name = payload.company_name
    if payload.national_id_or_reg is not None and payload.national_id_or_reg != user.national_id_or_reg:
        changes["national_id_or_reg"] = {"old": user.national_id_or_reg, "new": payload.national_id_or_reg}
        user.national_id_or_reg = payload.national_id_or_reg
    if payload.is_active is not None and payload.is_active != user.is_active:
        changes["is_active"] = {"old": user.is_active, "new": payload.is_active}
        user.is_active = payload.is_active

    # `department_id` uses `model_fields_set` (not `is not None`) because
    # `None` is itself a meaningful, explicit value here - "unassign this
    # agent from their department" - not just "field omitted."
    if "department_id" in payload.model_fields_set:
        new_department_id = payload.department_id
        if new_department_id is not None:
            resulting_role = payload.role if payload.role is not None else user.role
            if resulting_role not in DEPARTMENT_ELIGIBLE_ROLES:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="department_id can only be set for support_agent, dept_admin, or customer users.",
                )
            if db.get(Department, new_department_id) is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")
        if new_department_id != user.department_id:
            changes["department_id"] = {
                "old": str(user.department_id) if user.department_id else None,
                "new": str(new_department_id) if new_department_id else None,
            }
            user.department_id = new_department_id

    if payload.new_password is not None:
        user.password_hash = hash_password(payload.new_password)
        changes["password"] = {"old": None, "new": "reset"}

    if changes:
        record_audit_log(
            db,
            actor_user_id=current_admin.id,
            action="user.update",
            entity_type="user",
            entity_id=user.id,
            meta={"changes": changes},
        )

    db.commit()
    db.refresh(user)
    return user


# ---------------------------------------------------------------------------
# Customer 360 - GET /admin/customers[/{id}]
# Accessible by dept_admin (own-department customers only) and super_admin.
#
# Customer ownership is determined by User.department_id (the same FK that
# links staff to their department, now also used for customer ownership).
# This is intentionally separate from Ticket.department_id, which only
# records which department is handling a particular support ticket.
#
# A customer is assigned to a department by setting their User.department_id
# via PATCH /admin/users/{id} (super_admin only).  Newly registered
# customers always have department_id=NULL until explicitly assigned.
# ---------------------------------------------------------------------------


def _get_customer_or_404(
    db: Session,
    customer_id: uuid.UUID,
    current_admin: User,
) -> User:
    """
    Returns a User(role=customer) the current admin may access, or 404.

    super_admin → any customer.
    dept_admin  → only customers whose User.department_id matches the
                  admin's own department_id.

    404 is returned instead of 403 so callers cannot enumerate which
    customer IDs exist by probing with different admin tokens.
    """
    customer = db.scalar(
        select(User).where(User.id == customer_id, User.role == UserRole.customer)
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

    if current_admin.role == UserRole.super_admin:
        return customer

    # dept_admin: customer must be explicitly assigned to their department.
    if current_admin.department_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

    if customer.department_id != current_admin.department_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

    return customer


@router.get("/customers", response_model=list[CustomerSummaryOut])
def list_customers(
    search: str | None = Query(
        default=None,
        description="Case-insensitive partial match on phone_number, username, full_name, company_name, or national_id_or_reg.",
    ),
    is_active: bool | None = Query(default=None),
    current_admin: User = Depends(require_role(*CUSTOMER_360_ROLES)),
    db: Session = Depends(get_db),
) -> list[User]:
    """
    Lists customers accessible to the current admin.

    - super_admin: all users with role=customer.
    - dept_admin: only customers whose User.department_id matches the
      admin's own department.  Returns [] when the admin has no department.
    """
    stmt = select(User).where(User.role == UserRole.customer)

    if current_admin.role == UserRole.dept_admin:
        if current_admin.department_id is None:
            return []
        stmt = stmt.where(User.department_id == current_admin.department_id)

    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(
            User.phone_number.ilike(pattern)
            | User.username.ilike(pattern)
            | User.full_name.ilike(pattern)
            | User.company_name.ilike(pattern)
            | User.national_id_or_reg.ilike(pattern)
        )

    stmt = stmt.order_by(User.created_at.desc())
    return list(db.scalars(stmt))


@router.get("/customers/{customer_id}", response_model=CustomerProfileOut)
def get_customer(
    customer_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CUSTOMER_360_ROLES)),
    db: Session = Depends(get_db),
) -> User:
    """
    Returns the full safe profile for a single customer.

    dept_admin: scoped to customers in their own department (404 otherwise).
    super_admin: unrestricted.
    """
    return _get_customer_or_404(db, customer_id, current_admin)


@router.get("/customers/{customer_id}/overview", response_model=CustomerOverviewOut)
def get_customer_overview(
    customer_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CUSTOMER_360_ROLES)),
    db: Session = Depends(get_db),
) -> CustomerOverviewOut:
    """KPI summary reusing dashboard/service functions."""
    _get_customer_or_404(db, customer_id, current_admin)
    return CustomerOverviewOut(
        wallet_balance=get_wallet_balance(db, customer_id),
        open_ticket_count=get_open_ticket_count(db, customer_id),
        monthly_savings=get_monthly_savings(db, customer_id),
        cumulative_savings=get_cumulative_savings(db, customer_id),
    )


@router.get("/orders", response_model=list[AdminOrderOut])
def list_all_orders(
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> list[AdminOrderOut]:
    rows = db.execute(
        select(Order, User, Bill)
        .join(User, User.id == Order.user_id)
        .outerjoin(Bill, Bill.id == Order.bill_id)
        .order_by(Order.created_at.desc())
    ).all()

    return [
        AdminOrderOut(
            id=order.id,
            customer_id=user.id,
            phone_number=user.phone_number,
            full_name=user.full_name,
            company_name=user.company_name,
            bill_id=order.bill_id,
            bill_label=bill.label if bill else None,
            subscription_id=bill.subscription_id if bill else None,
            off_peak_kwh=order.off_peak_kwh,
            mid_peak_kwh=order.mid_peak_kwh,
            peak_kwh=order.peak_kwh,
            green_kwh=order.green_kwh,
            uninterruptible_kwh=order.uninterruptible_kwh,
            period_start=order.period_start,
            period_end=order.period_end,
            total_price=order.calculated_price,
            pricing_breakdown=order.pricing_breakdown,
            purchase_type=order.purchase_type,
            status=order.status,
            paid_at=order.paid_at,
            created_at=order.created_at,
            updated_at=order.updated_at,
        )
        for order, user, bill in rows
    ]
@router.get("/customers/{customer_id}/orders", response_model=list[OrderOut])
def list_customer_orders(
    customer_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CUSTOMER_360_ROLES)),
    db: Session = Depends(get_db),
) -> list[Order]:
    """All orders belonging to this customer. Reuses the existing OrderOut schema."""
    _get_customer_or_404(db, customer_id, current_admin)
    return list(
        db.scalars(
            select(Order).where(Order.user_id == customer_id).order_by(Order.created_at.desc())
        )
    )


@router.get("/customers/{customer_id}/consumption", response_model=list[ConsumptionHistoryPoint])
def get_customer_consumption(
    customer_id: uuid.UUID,
    months: int = Query(default=6, ge=1, le=24, description="Trailing calendar months to include."),
    current_admin: User = Depends(require_role(*CUSTOMER_360_ROLES)),
    db: Session = Depends(get_db),
) -> list[ConsumptionHistoryPoint]:
    """Electricity consumption history, reusing dashboard/service.get_consumption_history."""
    _get_customer_or_404(db, customer_id, current_admin)
    return get_consumption_history(db, customer_id, months)


@router.get("/customers/{customer_id}/wallet", response_model=WalletOut)
def get_customer_wallet(
    customer_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CUSTOMER_360_ROLES)),
    db: Session = Depends(get_db),
) -> Wallet:
    """Wallet balance for the customer.
    Creates a zero-balance wallet on first access (idempotent) so the
    endpoint always returns 200 — a customer with no deposits is still a
    customer with a wallet, just an empty one."""
    _get_customer_or_404(db, customer_id, current_admin)
    return get_or_create_wallet(db, customer_id)


@router.get("/customers/{customer_id}/wallet/transactions", response_model=list[WalletTransactionOut])
def list_customer_wallet_transactions(
    customer_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CUSTOMER_360_ROLES)),
    db: Session = Depends(get_db),
) -> list[WalletTransaction]:
    """Wallet transaction history for the customer."""
    _get_customer_or_404(db, customer_id, current_admin)
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == customer_id))
    if wallet is None:
        return []
    return list(
        db.scalars(
            select(WalletTransaction)
            .where(WalletTransaction.wallet_id == wallet.id)
            .order_by(WalletTransaction.created_at.desc())
        )
    )


@router.get("/customers/{customer_id}/transactions", response_model=list[AdminPaymentTransactionOut])
def list_customer_transactions(
    customer_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CUSTOMER_360_ROLES)),
    db: Session = Depends(get_db),
) -> list[PaymentTransaction]:
    """Gateway payment transactions for the customer. Reuses AdminPaymentTransactionOut."""
    _get_customer_or_404(db, customer_id, current_admin)
    return list(
        db.scalars(
            select(PaymentTransaction)
            .where(PaymentTransaction.user_id == customer_id)
            .order_by(PaymentTransaction.created_at.desc())
        )
    )


@router.get("/customers/{customer_id}/invoices", response_model=list[InvoiceOut])
def list_customer_invoices(
    customer_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CUSTOMER_360_ROLES)),
    db: Session = Depends(get_db),
) -> list[Invoice]:
    """Invoices (proforma and final) for the customer. Reuses InvoiceOut."""
    _get_customer_or_404(db, customer_id, current_admin)
    return list(
        db.scalars(
            select(Invoice).where(Invoice.user_id == customer_id).order_by(Invoice.created_at.desc())
        )
    )


@router.get("/customers/{customer_id}/bills", response_model=list[BillOut])
def list_customer_bills(
    customer_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CUSTOMER_360_ROLES)),
    db: Session = Depends(get_db),
) -> list[Bill]:
    """Saved electricity subscriptions (bills) for the customer. Reuses BillOut."""
    _get_customer_or_404(db, customer_id, current_admin)
    return list(
        db.scalars(
            select(Bill).where(Bill.user_id == customer_id).order_by(Bill.created_at.desc())
        )
    )


@router.get("/customers/{customer_id}/credit", response_model=AdminCustomerCreditOut)
def get_customer_credit(customer_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(require_role(*CUSTOMER_360_ROLES))):
    customer = _get_customer_or_404(db, customer_id, current_user)
    account = db.scalar(select(CreditAccount).where(CreditAccount.user_id == customer.id))
    requests = db.scalars(select(CreditRequest).where(CreditRequest.user_id == customer.id).order_by(CreditRequest.created_at.desc())).all()
    if not account:
        return AdminCustomerCreditOut(has_account=False, credit_account_id=None, credit_limit=Decimal("0"), repayment_days=None, credit_used=Decimal("0"), credit_remaining=Decimal("0"), current_debt=Decimal("0"), overdue_debt=Decimal("0"), next_due_date=None, requests=[AdminCustomerCreditRequestOut.model_validate(x) for x in requests], debts=[])
    debts = db.scalars(select(CreditDebt).where(CreditDebt.credit_account_id == account.id).order_by(CreditDebt.created_at.desc())).all()
    current_debt = sum((x.amount for x in debts if x.status == CreditDebtStatus.unpaid), Decimal("0"))
    overdue_debt = sum((x.amount for x in debts if x.status == CreditDebtStatus.overdue), Decimal("0"))
    credit_used = current_debt + overdue_debt
    open_debts = [x for x in debts if x.status in (CreditDebtStatus.unpaid, CreditDebtStatus.overdue)]
    next_due_date = min((x.due_date for x in open_debts), default=None)
    return AdminCustomerCreditOut(has_account=True, credit_account_id=account.id, credit_limit=account.credit_limit, repayment_days=account.repayment_days, credit_used=credit_used, credit_remaining=max(account.credit_limit - credit_used, Decimal("0")), current_debt=current_debt, overdue_debt=overdue_debt, next_due_date=next_due_date, requests=[AdminCustomerCreditRequestOut.model_validate(x) for x in requests], debts=[AdminCustomerCreditDebtOut.model_validate(x) for x in debts])


@router.patch("/customers/{customer_id}/credit", response_model=AdminCustomerCreditOut)
def update_customer_credit(customer_id: UUID, payload: AdminCustomerCreditUpdateIn, db: Session = Depends(get_db), current_user: User = Depends(require_role(*CUSTOMER_360_ROLES))):
    customer = _get_customer_or_404(db, customer_id, current_user)
    account = db.scalar(select(CreditAccount).where(CreditAccount.user_id == customer.id).with_for_update())
    if not account:
        raise HTTPException(status_code=404, detail="credit_account_not_found")
    debts = db.scalars(select(CreditDebt).where(CreditDebt.credit_account_id == account.id, CreditDebt.status.in_([CreditDebtStatus.unpaid, CreditDebtStatus.overdue]))).all()
    credit_used = sum((x.amount for x in debts), Decimal("0"))
    if payload.credit_limit < credit_used:
        raise HTTPException(status_code=409, detail="credit_limit_cannot_be_less_than_credit_used")
    old_limit, old_days = account.credit_limit, account.repayment_days
    account.credit_limit, account.repayment_days = payload.credit_limit, payload.repayment_days
    changes = {}
    if old_limit != account.credit_limit: changes["credit_limit"] = {"from": str(old_limit), "to": str(account.credit_limit)}
    if old_days != account.repayment_days: changes["repayment_days"] = {"from": old_days, "to": account.repayment_days}
    if changes:
        record_audit_log(db, actor_user_id=current_user.id, action="credit_account.update", entity_type="credit_account", entity_id=account.id, meta={"customer_id": str(customer.id), "changes": changes})
    db.commit()
    return get_customer_credit(customer_id, db, current_user)
@router.get("/customers/{customer_id}/tickets", response_model=list[AdminTicketOut])
def list_customer_tickets(
    customer_id: uuid.UUID,
    current_admin: User = Depends(require_role(*CUSTOMER_360_ROLES)),
    db: Session = Depends(get_db),
) -> list[Ticket]:
    """
    Support tickets for the customer.

    Ticket scoping rule (independent of customer ownership):
    - super_admin: all tickets owned by this customer.
    - dept_admin: only tickets whose Ticket.department_id matches the admin's
      own department. A ticket reassigned to a different department is NOT
      visible to the original dept_admin, even if the customer still belongs
      to them.
    """
    _get_customer_or_404(db, customer_id, current_admin)
    stmt = select(Ticket).where(Ticket.user_id == customer_id)
    if current_admin.role != UserRole.super_admin:
        stmt = stmt.where(Ticket.department_id == current_admin.department_id)
    stmt = stmt.order_by(Ticket.created_at.desc())
    return list(db.scalars(stmt))


# ---------------------------------------------------------------------------
# Departments - spec §7 "GET/POST/PATCH /admin/departments", §8 "assign
# agents". Agent assignment itself is set via `PATCH /admin/users/{id}`
# (`department_id`) - `GET /admin/departments/{id}/agents` is the read
# side, listing who's currently assigned.
# ---------------------------------------------------------------------------


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(
    # Read-only listing is open to every staff role, not just admins -
    # `support_agent`/`dept_admin` need it to label tickets by department
    # in `GET /admin/tickets`, even though department *management*
    # (create/rename, right below) stays `super_admin`-only.
    current_admin: User = Depends(require_role(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[Department]:
    return list(db.scalars(select(Department).order_by(Department.name)))


@router.get("/departments/{department_id}/agents", response_model=list[AdminUserOut])
def list_department_agents(
    department_id: uuid.UUID,
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> list[User]:
    if db.get(Department, department_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")
    # Explicitly restrict to staff roles so customers (who now can also have
    # department_id set for Customer 360 ownership) never appear in agent lists.
    stmt = (
        select(User)
        .where(
            User.department_id == department_id,
            User.role.in_(STAFF_ROLES_FOR_DEPARTMENT),
        )
        .order_by(User.full_name)
    )
    return list(db.scalars(stmt))


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreateIn,
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> Department:
    if db.scalar(select(Department).where(Department.name == payload.name)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A department with this name already exists.")
    department = Department(name=payload.name)
    db.add(department)
    db.flush()
    record_audit_log(
        db,
        actor_user_id=current_admin.id,
        action="department.create",
        entity_type="department",
        entity_id=department.id,
        meta={"name": department.name},
    )
    db.commit()
    db.refresh(department)
    return department


@router.patch("/departments/{department_id}", response_model=DepartmentOut)
def update_department(
    department_id: uuid.UUID,
    payload: DepartmentUpdateIn,
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> Department:
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")

    duplicate = db.scalar(
        select(Department).where(Department.name == payload.name, Department.id != department_id)
    )
    if duplicate is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A department with this name already exists.")

    old_name = department.name
    department.name = payload.name
    if old_name != payload.name:
        record_audit_log(
            db,
            actor_user_id=current_admin.id,
            action="department.update",
            entity_type="department",
            entity_id=department.id,
            meta={"changes": {"name": {"old": old_name, "new": payload.name}}},
        )
    db.commit()
    db.refresh(department)
    return department


# ---------------------------------------------------------------------------
# Tickets - spec §7 "GET/PATCH /admin/tickets", §8 "view all, reassign
# between departments, set priority/SLA".
# ---------------------------------------------------------------------------


@router.get("/tickets", response_model=list[AdminTicketOut])
def list_all_tickets(
    status_filter: TicketStatus | None = Query(default=None, alias="status"),
    department_id: uuid.UUID | None = Query(default=None),
    current_admin: User = Depends(require_role(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[Ticket]:
    stmt = select(Ticket)
    if status_filter is not None:
        stmt = stmt.where(Ticket.status == status_filter)

    if current_admin.role == UserRole.super_admin:
        if department_id is not None:
            stmt = stmt.where(Ticket.department_id == department_id)
    else:
        # `dept_admin`/`support_agent` are department-scoped per spec §10.
        # A staff member with no department assigned has no inbox at all.
        if current_admin.department_id is None:
            return []
        # Show tickets in their own department AND tickets not yet routed to
        # any department (department_id IS NULL). Unassigned tickets appear
        # in every department-member's inbox so they can claim/assign them;
        # once a ticket is routed to a specific department, only that
        # department's members (and super_admin) see it — tickets assigned to
        # a *different* department remain invisible, consistent with the
        # existing `_require_ticket_department_access` check (which already
        # treats NULL as "claimable by any department member").
        stmt = stmt.where(
            or_(
                Ticket.department_id == current_admin.department_id,
                Ticket.department_id.is_(None),
            )
        )

    stmt = stmt.order_by(Ticket.created_at.desc())
    return list(db.scalars(stmt))


@router.patch("/tickets/{ticket_id}", response_model=AdminTicketOut)
def update_any_ticket(
    ticket_id: uuid.UUID,
    payload: AdminTicketUpdateIn,
    current_admin: User = Depends(require_role(UserRole.dept_admin, UserRole.super_admin)),
    db: Session = Depends(get_db),
) -> Ticket:
    """`support_agent` can view tickets (above) but not mutate them - spec §10 says agents "view/respond", only `dept_admin`/`super_admin` "manage"."""
    ticket = db.scalar(select(Ticket).where(Ticket.id == ticket_id))
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")

    _require_ticket_department_access(current_admin, ticket)

    old_status = ticket.status
    changes: dict[str, dict[str, object]] = {}

    if payload.department_id is not None:
        if ticket.status == TicketStatus.closed:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot reassign a closed ticket.")
        _require_ticket_department_access(current_admin, ticket, target_department_id=payload.department_id)
        department = db.get(Department, payload.department_id)
        if department is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")
        if department.id != ticket.department_id:
            changes["department_id"] = {"old": str(ticket.department_id) if ticket.department_id else None, "new": str(department.id)}
        ticket.department_id = department.id
        if payload.status is None:
            apply_status_transition(ticket, TicketStatus.assigned)

    if payload.status is not None and payload.status != ticket.status:
        changes["status"] = {"old": ticket.status.value, "new": payload.status.value}
        apply_status_transition(ticket, payload.status)
    if payload.priority is not None and payload.priority != ticket.priority:
        changes["priority"] = {"old": ticket.priority.value, "new": payload.priority.value}
        ticket.priority = payload.priority
    if "sla_due_at" in payload.model_fields_set and payload.sla_due_at != ticket.sla_due_at:
        changes["sla_due_at"] = {
            "old": ticket.sla_due_at.isoformat() if ticket.sla_due_at else None,
            "new": payload.sla_due_at.isoformat() if payload.sla_due_at else None,
        }
        ticket.sla_due_at = payload.sla_due_at

    if changes:
        record_audit_log(
            db,
            actor_user_id=current_admin.id,
            action="ticket.update",
            entity_type="ticket",
            entity_id=ticket.id,
            meta={"changes": changes},
        )

    db.commit()
    db.refresh(ticket)

    notify_ticket_status_change_if_changed(db, ticket, old_status)
    return ticket


# ---------------------------------------------------------------------------
# Transactions - spec §7 "GET /admin/transactions". Same filters as the
# regular `GET /transactions`, minus the ownership restriction, plus an
# extra `user_id` filter for looking up one customer's history.
# ---------------------------------------------------------------------------


@router.get("/transactions", response_model=list[AdminPaymentTransactionOut])
def list_all_transactions(
    status_filter: PaymentTransactionStatus | None = Query(default=None, alias="status"),
    gateway: str | None = Query(default=None),
    user_id: uuid.UUID | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> list[PaymentTransaction]:
    stmt = select(PaymentTransaction)
    if status_filter is not None:
        stmt = stmt.where(PaymentTransaction.status == status_filter)
    if gateway is not None:
        stmt = stmt.where(PaymentTransaction.gateway == gateway)
    if user_id is not None:
        stmt = stmt.where(PaymentTransaction.user_id == user_id)
    if date_from is not None:
        stmt = stmt.where(PaymentTransaction.created_at >= _day_start(date_from))
    if date_to is not None:
        stmt = stmt.where(PaymentTransaction.created_at <= _day_end(date_to))
    stmt = stmt.order_by(PaymentTransaction.created_at.desc())
    return list(db.scalars(stmt))


# ---------------------------------------------------------------------------
# Wallet withdrawals - spec §7 "POST /admin/wallet-withdrawals/{id}/approve
# | /reject", §8 "approve/reject wallet withdrawals". The listing endpoint
# below isn't in the spec's literal endpoint list, but without it there's
# no way for an admin to discover which transaction IDs are waiting on
# them (payment_transactions deliberately never includes withdrawals - see
# transactions/models.py) - added for real usability.
# ---------------------------------------------------------------------------


def _withdrawal_out(txn: WalletTransaction, user_id: uuid.UUID) -> AdminWalletWithdrawalOut:
    return AdminWalletWithdrawalOut(
        id=txn.id,
        wallet_id=txn.wallet_id,
        user_id=user_id,
        amount=txn.amount,
        status=txn.status,
        created_at=txn.created_at,
    )


def _get_withdrawal_or_404(db: Session, transaction_id: uuid.UUID) -> tuple[WalletTransaction, Wallet]:
    txn = db.scalar(
        select(WalletTransaction).where(
            WalletTransaction.id == transaction_id, WalletTransaction.type == WalletTransactionType.withdraw
        )
    )
    if txn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet withdrawal not found.")
    wallet = db.get(Wallet, txn.wallet_id)
    if wallet is None:  # pragma: no cover - a wallet_transactions row always has a wallet
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found.")
    return txn, wallet


@router.get("/wallet-withdrawals", response_model=list[AdminWalletWithdrawalOut])
def list_wallet_withdrawals(
    status_filter: WalletTransactionStatus | None = Query(
        default=WalletTransactionStatus.pending, alias="status"
    ),
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> list[AdminWalletWithdrawalOut]:
    stmt = (
        select(WalletTransaction, Wallet.user_id)
        .join(Wallet, Wallet.id == WalletTransaction.wallet_id)
        .where(WalletTransaction.type == WalletTransactionType.withdraw)
    )
    if status_filter is not None:
        stmt = stmt.where(WalletTransaction.status == status_filter)
    stmt = stmt.order_by(WalletTransaction.created_at.desc())

    return [_withdrawal_out(txn, user_id) for txn, user_id in db.execute(stmt).all()]


@router.post("/wallet-withdrawals/{transaction_id}/approve", response_model=AdminWalletWithdrawalOut)
def approve_withdrawal(
    transaction_id: uuid.UUID,
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> AdminWalletWithdrawalOut:
    txn, wallet = _get_withdrawal_or_404(db, transaction_id)
    try:
        txn = resolve_transaction(db, wallet, txn, WalletTransactionStatus.success)
    except TransactionAlreadyResolvedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    record_audit_log(
        db,
        actor_user_id=current_admin.id,
        action="wallet_withdrawal.approve",
        entity_type="wallet_transaction",
        entity_id=txn.id,
        meta={"amount": str(txn.amount), "user_id": str(wallet.user_id)},
    )
    db.commit()

    owner = db.get(User, wallet.user_id)
    if owner is not None:
        send_notification(
            db,
            user=owner,
            channel=NotificationChannel.sms,
            template_key="wallet_withdrawal_approved",
            message=f"Your wallet withdrawal of {txn.amount:,.0f} Toman has been approved.",
            payload={"transaction_id": str(txn.id), "amount": str(txn.amount)},
        )

    return _withdrawal_out(txn, wallet.user_id)


@router.post("/wallet-withdrawals/{transaction_id}/reject", response_model=AdminWalletWithdrawalOut)
def reject_withdrawal(
    transaction_id: uuid.UUID,
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> AdminWalletWithdrawalOut:
    txn, wallet = _get_withdrawal_or_404(db, transaction_id)
    try:
        txn = resolve_transaction(db, wallet, txn, WalletTransactionStatus.failed)
    except TransactionAlreadyResolvedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    record_audit_log(
        db,
        actor_user_id=current_admin.id,
        action="wallet_withdrawal.reject",
        entity_type="wallet_transaction",
        entity_id=txn.id,
        meta={"amount": str(txn.amount), "user_id": str(wallet.user_id)},
    )
    db.commit()
    return _withdrawal_out(txn, wallet.user_id)


# ---------------------------------------------------------------------------
# Pricing config - spec §7 "GET/PATCH /admin/pricing-config", §4.5
# ("pricing is data, not code"), §8 "edit pricing_config (no code change
# needed)".
# ---------------------------------------------------------------------------


@router.get("/pricing-config", response_model=list[PricingConfigItemOut])
def list_pricing_config(
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> list[PricingConfig]:
    return list(db.scalars(select(PricingConfig).order_by(PricingConfig.key)))


@router.patch("/pricing-config", response_model=list[PricingConfigItemOut])
def update_pricing_config(
    payload: PricingConfigUpdateIn,
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> list[PricingConfig]:
    changes: dict[str, dict[str, object]] = {}

    for key, value in payload.updates.items():
        if key in KNOWN_RATE_KEYS:
            if "rate" not in value:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"'{key}' requires a 'rate' field."
                )
            try:
                Decimal(str(value["rate"]))
            except (InvalidOperation, ValueError):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"'{key}.rate' must be numeric."
                )

        row = db.scalar(select(PricingConfig).where(PricingConfig.key == key))
        if row is None:
            row = PricingConfig(key=key, value=value)
            db.add(row)
            changes[key] = {"old": None, "new": value}
        else:
            changes[key] = {"old": row.value, "new": value}
            row.value = value
        row.updated_by = current_admin.id

    if changes:
        record_audit_log(
            db,
            actor_user_id=current_admin.id,
            action="pricing_config.update",
            entity_type="pricing_config",
            entity_id=current_admin.id,  # no single entity - this call can touch several keys at once
            meta={"changes": changes},
        )

    db.commit()
    return list(db.scalars(select(PricingConfig).order_by(PricingConfig.key)))


# ---------------------------------------------------------------------------
# Audit log - spec §8 "Audit log of all sensitive admin actions". Not in
# the spec's literal §7 endpoint list, but there'd be no way to actually
# review the trail otherwise.
# ---------------------------------------------------------------------------


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(
    actor_user_id: uuid.UUID | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    entity_id: uuid.UUID | None = Query(default=None),
    action: str | None = Query(default=None, description="Exact match, e.g. 'user.update'."),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    stmt = select(AuditLog)
    if actor_user_id is not None:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    if entity_type is not None:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if action is not None:
        stmt = stmt.where(AuditLog.action == action)
    if date_from is not None:
        stmt = stmt.where(AuditLog.created_at >= _day_start(date_from))
    if date_to is not None:
        stmt = stmt.where(AuditLog.created_at <= _day_end(date_to))
    stmt = stmt.order_by(AuditLog.created_at.desc())
    return list(db.scalars(stmt))


# ---------------------------------------------------------------------------
# System settings - spec §8 "System Settings (active gateway/SMS provider,
# transaction thresholds)", `super_admin` only. Read-only - see
# `SystemSettingsOut`'s docstring for why there's no PATCH counterpart yet.
# ---------------------------------------------------------------------------


@router.get("/settings", response_model=SystemSettingsOut)
def get_system_settings(
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
) -> SystemSettingsOut:
    return SystemSettingsOut(
        app_name=app_settings.APP_NAME,
        environment=app_settings.ENV,
        sms_provider=app_settings.SMS_PROVIDER or "mock",
        payment_gateway=app_settings.PAYMENT_GATEWAY or "mock",
        price_engine_mode=app_settings.PRICE_ENGINE_MODE,
        bill_extraction_mode=app_settings.BILL_EXTRACTION_MODE,
        optimizer_mode=app_settings.OPTIMIZER_MODE,
        proforma_validity_days=app_settings.PROFORMA_VALIDITY_DAYS,
    )


# ---------------------------------------------------------------------------
# Reports - spec §7 "GET /admin/reports/sales", "GET /admin/reports/support"
# and §8 "periodic sales/revenue, aggregate consumption, support
# performance ... export Excel/PDF". The aggregation itself lives in
# reports.py so the JSON and `/export` endpoints below can never disagree;
# rendering to a downloadable file lives in export.py.
# ---------------------------------------------------------------------------

ExportFormat = Literal["xlsx", "pdf"]

_EXPORT_MEDIA_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


@router.get("/reports/sales", response_model=SalesReportOut)
def sales_report(
    date_from: date | None = Query(default=None, description="Filters by when the order was PAID, not created."),
    date_to: date | None = Query(default=None),
    # Sales/revenue is financial data - stays with the rest of "finance"
    # as `super_admin`-only, unlike the support report (see below).
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> SalesReportOut:
    return compute_sales_report(db, date_from, date_to)


@router.get("/reports/sales/export")
def export_sales_report(
    format: ExportFormat = Query(default="xlsx"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    current_admin: User = Depends(require_role(*SUPER_ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> Response:
    report = compute_sales_report(db, date_from, date_to)
    content = sales_report_to_xlsx(report) if format == "xlsx" else sales_report_to_pdf(report)
    return Response(
        content=content,
        media_type=_EXPORT_MEDIA_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="sales_report.{format}"'},
    )


@router.get("/reports/support", response_model=SupportReportOut)
def support_report(
    date_from: date | None = Query(default=None, description="Filters by when the ticket was created."),
    date_to: date | None = Query(default=None),
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> SupportReportOut:
    return compute_support_report(db, date_from, date_to)


@router.get("/reports/support/export")
def export_support_report(
    format: ExportFormat = Query(default="xlsx"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> Response:
    report = compute_support_report(db, date_from, date_to)
    content = support_report_to_xlsx(report) if format == "xlsx" else support_report_to_pdf(report)
    return Response(
        content=content,
        media_type=_EXPORT_MEDIA_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="support_report.{format}"'},
    )

@router.get("/credit-requests", response_model=list[AdminCreditRequestOut])
def list_credit_requests(
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(CreditRequest, User)
        .join(User, User.id == CreditRequest.user_id)
        .order_by(CreditRequest.created_at.desc())
    ).all()
    return [
        {
            "id": request.id,
            "user_id": request.user_id,
            "phone_number": user.phone_number,
            "full_name": user.full_name,
            "company_name": user.company_name,
            "off_peak_kwh": request.off_peak_kwh,
            "mid_peak_kwh": request.mid_peak_kwh,
            "peak_kwh": request.peak_kwh,
            "period_start": request.period_start,
            "period_end": request.period_end,
            "total_price": request.total_price,
            "pricing_breakdown": request.pricing_breakdown,
            "status": request.status.value,
            "created_at": request.created_at,
            "updated_at": request.updated_at,
        }
        for request, user in rows
    ]

@router.get("/credit-requests/{request_id}", response_model=AdminCreditRequestDetailOut)
def get_credit_request(
    request_id: uuid.UUID,
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> AdminCreditRequestDetailOut:
    row = db.execute(
        select(CreditRequest, User)
        .join(User, User.id == CreditRequest.user_id)
        .where(CreditRequest.id == request_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Credit request not found")
    request, user = row
    account = db.execute(
        select(CreditAccount).where(CreditAccount.user_id == user.id)
    ).scalar_one_or_none()
    return {
        "id": request.id,
        "user_id": request.user_id,
        "phone_number": user.phone_number,
        "full_name": user.full_name,
        "company_name": user.company_name,
        "off_peak_kwh": request.off_peak_kwh,
        "mid_peak_kwh": request.mid_peak_kwh,
        "peak_kwh": request.peak_kwh,
        "period_start": request.period_start,
        "period_end": request.period_end,
        "total_price": request.total_price,
        "pricing_breakdown": request.pricing_breakdown,
        "status": request.status.value,
        "created_at": request.created_at,
        "updated_at": request.updated_at,
        "national_id_or_reg": user.national_id_or_reg,
        "username": user.username,
        "credit_limit": account.credit_limit if account else Decimal("0"),
        "has_credit_account": account is not None,
    }


@router.post("/credit-requests/{request_id}/approve", response_model=AdminCreditRequestActionOut)
def approve_credit_request(
    request_id: uuid.UUID,
    payload: AdminCreditRequestApproveIn,
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> AdminCreditRequestActionOut:
    row = db.execute(
        select(CreditRequest, User)
        .join(User, User.id == CreditRequest.user_id)
        .where(CreditRequest.id == request_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Credit request not found")
    request, user = row
    if request.status != CreditRequestStatus.pending_review:
        raise HTTPException(status_code=409, detail="Credit request is already resolved")
    account = db.execute(
        select(CreditAccount).where(CreditAccount.user_id == user.id)
    ).scalar_one_or_none()
    if account is None:
        account = CreditAccount(
            user_id=user.id,
            credit_limit=payload.credit_limit,
            repayment_days=payload.repayment_days,
        )
        db.add(account)
    else:
        account.credit_limit = payload.credit_limit
        account.repayment_days = payload.repayment_days
    request.status = CreditRequestStatus.approved
    db.commit()
    return {
        "id": request.id,
        "status": request.status.value,
        "credit_limit": payload.credit_limit,
        "repayment_days": payload.repayment_days,
        "message": "Credit request approved",
    }


@router.post("/credit-requests/{request_id}/reject", response_model=AdminCreditRequestActionOut)
def reject_credit_request(
    request_id: uuid.UUID,
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
    note: str | None = Query(default=None, max_length=1000),
) -> AdminCreditRequestActionOut:
    request = db.get(CreditRequest, request_id)
    if request is None:
        raise HTTPException(status_code=404, detail="Credit request not found")
    if request.status != CreditRequestStatus.pending_review:
        raise HTTPException(status_code=409, detail="Credit request is already resolved")
    request.status = CreditRequestStatus.rejected
    db.commit()
    return {
        "id": request.id,
        "status": request.status.value,
        "credit_limit": Decimal("0"),
        "repayment_days": None,
        "message": note or "Credit request rejected",
    }
