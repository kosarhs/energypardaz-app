"""Request/response shapes for the `admin` module - spec §7 ("Admin") and §8 ("Admin Panel")."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.tickets.models import TicketPriority, TicketStatus
from app.modules.transactions.models import PaymentRelatedType, PaymentTransactionStatus
from app.modules.users.models import UserRole
from app.modules.wallet.models import WalletTransactionStatus

# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    phone_number: str
    username: str | None
    national_id_or_reg: str | None
    full_name: str | None
    company_name: str | None
    role: UserRole
    department_id: UUID | None
    is_active: bool
    has_password: bool
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Customer 360 - safe schemas that deliberately omit every auth credential.
# Never include: password, password_hash, JWT, access_token, refresh_token.
# ---------------------------------------------------------------------------


class AdminCreditRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    phone_number: str
    full_name: str | None
    company_name: str | None
    off_peak_kwh: Decimal
    mid_peak_kwh: Decimal
    peak_kwh: Decimal
    period_start: date
    period_end: date
    total_price: Decimal
    pricing_breakdown: dict
    status: str
    created_at: datetime
    updated_at: datetime

class AdminOrderOut(BaseModel):
    id: UUID
    customer_id: UUID
    phone_number: str
    full_name: str | None
    company_name: str | None

    bill_id: UUID | None
    bill_label: str | None
    subscription_id: str | None

    off_peak_kwh: Decimal
    mid_peak_kwh: Decimal
    peak_kwh: Decimal
    green_kwh: Decimal
    uninterruptible_kwh: Decimal

    period_start: date
    period_end: date
    total_price: Decimal
    pricing_breakdown: dict[str, Any]

    purchase_type: str
    status: str
    paid_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AdminCreditRequestDetailOut(AdminCreditRequestOut):
    national_id_or_reg: str | None
    username: str | None
    credit_limit: Decimal
    has_credit_account: bool


class AdminCreditRequestApproveIn(BaseModel):
    credit_limit: Decimal = Field(..., gt=0)
    repayment_days: int = Field(..., gt=0, le=3650)
    note: str | None = Field(default=None, max_length=1000)


class AdminCreditRequestActionOut(BaseModel):
    id: UUID
    status: str
    credit_limit: Decimal
    repayment_days: int | None
    message: str

class AdminCustomerCreditRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    off_peak_kwh: Decimal
    mid_peak_kwh: Decimal
    peak_kwh: Decimal
    period_start: date
    period_end: date
    total_price: Decimal
    status: str
    created_at: datetime
    updated_at: datetime


class AdminCustomerCreditDebtOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    order_id: UUID
    amount: Decimal
    purchase_date: datetime
    due_date: date
    status: str
    settled_at: datetime | None
    delay_days: int


class AdminCustomerCreditOut(BaseModel):
    has_account: bool
    credit_account_id: UUID | None
    credit_limit: Decimal
    repayment_days: int | None
    credit_used: Decimal
    credit_remaining: Decimal
    current_debt: Decimal
    overdue_debt: Decimal
    next_due_date: date | None
    requests: list[AdminCustomerCreditRequestOut]
    debts: list[AdminCustomerCreditDebtOut]


class AdminCustomerCreditUpdateIn(BaseModel):
    credit_limit: Decimal = Field(..., gt=0)
    repayment_days: int = Field(..., gt=0, le=3650)

class CustomerSummaryOut(BaseModel):
    """Safe summary for the customer list (GET /admin/customers).
    Kept intentionally minimal — only fields useful for search/identification."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    phone_number: str
    username: str | None
    full_name: str | None
    company_name: str | None
    national_id_or_reg: str | None
    role: UserRole          # always "customer" — confirms no staff data leaks through
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CustomerProfileOut(BaseModel):
    """Full safe profile for the customer detail view (GET /admin/customers/{id}).
    Includes every customer-facing field except authentication credentials."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    phone_number: str
    username: str | None
    full_name: str | None
    company_name: str | None
    national_id_or_reg: str | None
    role: UserRole
    department_id: UUID | None
    is_active: bool
    marketing_opt_in: bool
    created_at: datetime
    updated_at: datetime


class CustomerOverviewOut(BaseModel):
    """KPI summary for GET /admin/customers/{id}/overview.
    All numbers come from dashboard/service.py — nothing invented here."""

    wallet_balance: Decimal
    open_ticket_count: int
    monthly_savings: Decimal
    cumulative_savings: Decimal


class AdminUserUpdateIn(BaseModel):
    """
    Every field optional - send only what you want to change. The whole
    `PATCH /admin/users/{id}` endpoint is `super_admin`-only (spec §8:
    "RBAC management (super-admin only)", and §10 grants user management
    to `super_admin`'s "full access" only, not `dept_admin`) - enforced in
    the router via `require_role`, not here.

    `department_id` is the "assign agents [to departments]" behavior note
    (§8) - only valid for `support_agent`/`dept_admin` accounts (checked
    in the router against the user's *resulting* role, i.e. after any
    `role` change in the same request). Send `null` explicitly to clear it.
    """

    full_name: str | None = None
    company_name: str | None = None
    national_id_or_reg: str | None = None
    is_active: bool | None = None
    role: UserRole | None = None
    department_id: UUID | None = Field(default=None, description="Send explicitly (including null) to change.")
    new_password: str | None = Field(default=None, min_length=8, description="Admin-triggered password reset.")

    # Pydantic can't tell "field omitted" from "field explicitly set to
    # null" unless we ask for it - `model_fields_set` (below, used in the
    # router) is what actually distinguishes the two for `department_id`.


# ---------------------------------------------------------------------------
# Departments
# ---------------------------------------------------------------------------


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    created_at: datetime


class DepartmentCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)

    @field_validator("name")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("must not be blank")
        return v


class DepartmentUpdateIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)

    @field_validator("name")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("must not be blank")
        return v


# ---------------------------------------------------------------------------
# Tickets (admin-wide oversight)
# ---------------------------------------------------------------------------


class AdminTicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    department_id: UUID | None
    category: str
    priority: TicketPriority
    status: TicketStatus
    subject: str
    sla_due_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AdminTicketUpdateIn(BaseModel):
    """
    All fields optional. Setting `department_id` follows the same "can't
    reassign a closed ticket" rule as `PATCH /tickets/{id}/assign`, and -
    unless `status` is also given in the same request - auto-flips status
    to `assigned`, same as that endpoint. `sla_due_at` is the "set ...
    SLA" behavior note (§8) - a deadline the support-report endpoint later
    reports as "overdue" once passed on a still-open ticket.
    """

    status: TicketStatus | None = None
    priority: TicketPriority | None = None
    department_id: UUID | None = None
    sla_due_at: datetime | None = None


# ---------------------------------------------------------------------------
# Transactions (admin-wide, across all users)
# ---------------------------------------------------------------------------


class AdminPaymentTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    related_type: PaymentRelatedType
    related_id: UUID
    amount: Decimal
    gateway: str
    gateway_ref: str
    status: PaymentTransactionStatus
    created_at: datetime


# ---------------------------------------------------------------------------
# Wallet withdrawals (finance approval queue)
# ---------------------------------------------------------------------------


class AdminWalletWithdrawalOut(BaseModel):
    id: UUID
    wallet_id: UUID
    user_id: UUID
    amount: Decimal
    status: WalletTransactionStatus
    created_at: datetime


# ---------------------------------------------------------------------------
# Pricing config
# ---------------------------------------------------------------------------


class PricingConfigItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    value: dict[str, Any]
    updated_by: UUID | None
    updated_at: datetime


class PricingConfigUpdateIn(BaseModel):
    """
    `updates` maps a `pricing_config.key` to its new `value` JSON blob,
    e.g. `{"rate_off_peak": {"rate": 320, "unit": "toman_per_kwh"}}`.
    Multiple keys can be updated in one request. Unknown keys are created
    (upsert) so new config can be introduced without a migration; the
    three known time-of-use rate keys are validated to still have a
    numeric `rate` field, since `purchase/pricing.py` depends on that
    shape.
    """

    updates: dict[str, dict[str, Any]] = Field(min_length=1)


# ---------------------------------------------------------------------------
# Audit log / activity history
# ---------------------------------------------------------------------------


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_user_id: UUID
    action: str
    entity_type: str
    entity_id: UUID
    meta: dict[str, Any]
    created_at: datetime


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


class ReportPeriod(BaseModel):
    date_from: date | None
    date_to: date | None


class ConsumptionTotals(BaseModel):
    off_peak_kwh: Decimal
    mid_peak_kwh: Decimal
    peak_kwh: Decimal
    total_kwh: Decimal


class SalesReportOut(BaseModel):
    period: ReportPeriod
    paid_order_count: int
    total_revenue: Decimal
    average_order_value: Decimal
    consumption: ConsumptionTotals


class SupportDepartmentBreakdown(BaseModel):
    department_id: UUID | None
    department_name: str
    ticket_count: int


class SupportReportOut(BaseModel):
    period: ReportPeriod
    total_tickets: int
    open_tickets: int
    closed_tickets: int
    overdue_tickets: int
    average_resolution_hours: float | None
    by_department: list[SupportDepartmentBreakdown]


# ---------------------------------------------------------------------------
# System settings (read-only) - spec §8 "System Settings (active gateway/
# SMS provider, transaction thresholds)". These are `.env`-configured
# (`app/core/config.py`), not a DB-backed table, so there's nothing to
# PATCH yet without adding real persistence + a restart/reload story for
# the process actually reading it - this endpoint is deliberately
# read-only, surfacing what's already true instead of pretending to let a
# `super_admin` change it from the UI.
# ---------------------------------------------------------------------------


class SystemSettingsOut(BaseModel):
    app_name: str
    environment: str
    sms_provider: str
    payment_gateway: str
    price_engine_mode: str
    bill_extraction_mode: str
    optimizer_mode: str
    proforma_validity_days: int
