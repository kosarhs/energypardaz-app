"""Response shapes for the `dashboard` endpoints - all money in Toman, spec §7."""

from decimal import Decimal

from pydantic import BaseModel


class DashboardSummaryOut(BaseModel):
    monthly_savings: Decimal
    cumulative_savings: Decimal
    wallet_balance: Decimal
    open_ticket_count: int


class ConsumptionHistoryPoint(BaseModel):
    period: str  # "YYYY-MM"
    off_peak_kwh: Decimal
    mid_peak_kwh: Decimal
    peak_kwh: Decimal
    total_kwh: Decimal


class PaymentHistoryPoint(BaseModel):
    period: str  # "YYYY-MM"
    total_amount: Decimal
