"""
Admin endpoints - spec §7 ("Admin") and §8 ("Admin Panel").

Every endpoint here requires `dept_admin` or `super_admin`. Spec §10's RBAC
table actually draws a finer line - `dept_admin` is scoped to "manage
tickets + agents within their department" while `super_admin` alone gets
"full access: users, roles, pricing config, all reports" - but per explicit
product direction this module treats the two roles as equally "admin" for
Phase 1, with ONE narrower carve-out that still follows the table exactly:
changing a user's `role` (i.e. RBAC itself) stays `super_admin`-only, per
§8's own "RBAC management (super-admin only)" note. Tightening the rest of
this per-endpoint later (e.g. restricting pricing-config to super_admin
too) is a one-line change to `ADMIN_ROLES` usages, not a redesign.

Covers: user management (incl. department/agent assignment), department
CRUD, ticket oversight (view/reassign/SLA for ALL tickets, not just your
own), admin-wide transaction viewing, wallet withdrawal approve/reject,
pricing_config edits, sales/support reports (JSON + Excel/PDF export, see
`/export` endpoints below), and an audit trail of every mutating action
above (`record_audit_log`, called at the end of every handler that changes
something). NOT built here: content/FAQ management, notification
templates, and system settings (active gateway/SMS provider, transaction
thresholds).
"""

import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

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
    AdminPaymentTransactionOut,
    AdminTicketOut,
    AdminTicketUpdateIn,
    AdminUserOut,
    AdminUserUpdateIn,
    AdminWalletWithdrawalOut,
    AuditLogOut,
    DepartmentCreateIn,
    DepartmentOut,
    DepartmentUpdateIn,
    PricingConfigItemOut,
    PricingConfigUpdateIn,
    SalesReportOut,
    SupportReportOut,
)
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

ADMIN_ROLES = (UserRole.dept_admin, UserRole.super_admin)
STAFF_ROLES_FOR_DEPARTMENT = (UserRole.support_agent, UserRole.dept_admin)
KNOWN_RATE_KEYS = {"rate_off_peak", "rate_mid_peak", "rate_peak"}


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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    changes: dict[str, dict[str, object]] = {}

    if payload.role is not None:
        if current_admin.role != UserRole.super_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only super_admin can change a user's role.",
            )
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
            if resulting_role not in STAFF_ROLES_FOR_DEPARTMENT:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="department_id can only be set for support_agent or dept_admin users.",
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
# Departments - spec §7 "GET/POST/PATCH /admin/departments", §8 "assign
# agents". Agent assignment itself is set via `PATCH /admin/users/{id}`
# (`department_id`) - `GET /admin/departments/{id}/agents` is the read
# side, listing who's currently assigned.
# ---------------------------------------------------------------------------


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[Department]:
    return list(db.scalars(select(Department).order_by(Department.name)))


@router.get("/departments/{department_id}/agents", response_model=list[AdminUserOut])
def list_department_agents(
    department_id: uuid.UUID,
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[User]:
    if db.get(Department, department_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")
    stmt = select(User).where(User.department_id == department_id).order_by(User.full_name)
    return list(db.scalars(stmt))


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreateIn,
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[Ticket]:
    stmt = select(Ticket)
    if status_filter is not None:
        stmt = stmt.where(Ticket.status == status_filter)
    if department_id is not None:
        stmt = stmt.where(Ticket.department_id == department_id)
    stmt = stmt.order_by(Ticket.created_at.desc())
    return list(db.scalars(stmt))


@router.patch("/tickets/{ticket_id}", response_model=AdminTicketOut)
def update_any_ticket(
    ticket_id: uuid.UUID,
    payload: AdminTicketUpdateIn,
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> Ticket:
    ticket = db.scalar(select(Ticket).where(Ticket.id == ticket_id))
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")

    old_status = ticket.status
    changes: dict[str, dict[str, object]] = {}

    if payload.department_id is not None:
        if ticket.status == TicketStatus.closed:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot reassign a closed ticket.")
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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[PricingConfig]:
    return list(db.scalars(select(PricingConfig).order_by(PricingConfig.key)))


@router.patch("/pricing-config", response_model=list[PricingConfigItemOut])
def update_pricing_config(
    payload: PricingConfigUpdateIn,
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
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
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> SalesReportOut:
    return compute_sales_report(db, date_from, date_to)


@router.get("/reports/sales/export")
def export_sales_report(
    format: ExportFormat = Query(default="xlsx"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    current_admin: User = Depends(require_role(*ADMIN_ROLES)),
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
