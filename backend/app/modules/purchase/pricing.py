"""
Time-of-use (TOU) tariff pricing engine - spec §4.5 ("pricing is data, not
code") and the business owner's real rate definitions.

`calculate_purchase_price` is a pure function - no database access, no
side effects - which makes it trivial to unit test in isolation (see
tests/test_purchase_pricing.py). The three rates it needs come from
`get_rates_from_pricing_config` below, which is the only part of this file
that touches the database.

All money math uses Python's `Decimal` exclusively - never `float` - per
the project's non-negotiable financial-accuracy rule. Amounts are in
**Toman**, never Rial.
"""
from datetime import datetime
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.purchase.models import PricingConfig

RATE_KEYS: dict[str, str] = {
    "off_peak": "rate_off_peak",
    "mid_peak": "rate_mid_peak",
    "peak": "rate_peak",
    "green": "rate_green",
    "uninterruptible": "rate_uninterruptible",
}

TOMAN_QUANTIZE = Decimal("0.01")


class PricingConfigMissingError(RuntimeError):
    """A required pricing_config row is missing - should never happen once the seed migration has run."""


@dataclass
class PurchasePriceResult:
    total_price: Decimal
    breakdown: dict[str, Any]


def _display_number(value: Decimal) -> int | float:
    """
    Converts a Decimal into a plain JSON number for the `pricing_breakdown`
    *display* field only - the authoritative `calculated_price` column
    (and every intermediate step of the calculation below) always uses the
    real Decimal, untouched. Whole amounts show as `300`, not `300.0`.
    """
    if value == value.to_integral_value():
        return int(value)
    return float(value)


# فارسی: منطق قیمت‌گذاری بر اساس ساعات مصرف (تعرفه زمان‌محور)
#
# مصرف برق در سه بازه محاسبه می‌شود: کم‌مصرف (off_peak)، میان‌مصرف
# (mid_peak) و پرمصرف (peak). هر بازه نرخ جداگانه‌ای دارد که از جدول
# pricing_config خوانده می‌شود، نه از کد برنامه - چون این نرخ‌ها تصمیمی
# کسب‌وکاری هستند و باید بدون نیاز به تغییر کد، توسط مدیر سیستم از پنل
# ادمین قابل ویرایش باشند.
#
# قیمت نهایی به این صورت محاسبه می‌شود:
#   قیمت نهایی = (مصرف کم‌مصرف × نرخ کم‌مصرف)
#              + (مصرف میان‌مصرف × نرخ میان‌مصرف)
#              + (مصرف پرمصرف × نرخ پرمصرف)
#
# تمام محاسبات با نوع Decimal انجام می‌شود، نه float، تا خطای گرد کردن
# اعشار (که در محاسبات مالی با float رایج است) پیش نیاید.
def calculate_purchase_price(
    off_peak_kwh: Decimal,
    mid_peak_kwh: Decimal,
    peak_kwh: Decimal,
    green_kwh: Decimal,
    uninterruptible_kwh: Decimal,
    rate_off_peak: Decimal,
    rate_mid_peak: Decimal,
    rate_peak: Decimal,
    rate_green: Decimal,
    rate_uninterruptible: Decimal,
) -> PurchasePriceResult:
    off_peak_subtotal = off_peak_kwh * rate_off_peak
    mid_peak_subtotal = mid_peak_kwh * rate_mid_peak
    peak_subtotal = peak_kwh * rate_peak
    green_subtotal = green_kwh * rate_green
    uninterruptible_subtotal = uninterruptible_kwh * rate_uninterruptible

    total_price = (
        off_peak_subtotal
        + mid_peak_subtotal
        + peak_subtotal
        + green_subtotal
        + uninterruptible_subtotal
    ).quantize(TOMAN_QUANTIZE, rounding=ROUND_HALF_UP)

    breakdown = {
        "off_peak": {
            "kwh": _display_number(off_peak_kwh),
            "rate": _display_number(rate_off_peak),
            "subtotal": _display_number(off_peak_subtotal),
        },
        "mid_peak": {
            "kwh": _display_number(mid_peak_kwh),
            "rate": _display_number(rate_mid_peak),
            "subtotal": _display_number(mid_peak_subtotal),
        },
        "peak": {
            "kwh": _display_number(peak_kwh),
            "rate": _display_number(rate_peak),
            "subtotal": _display_number(peak_subtotal),
        },
        "green": {
            "kwh": _display_number(green_kwh),
            "rate": _display_number(rate_green),
            "subtotal": _display_number(green_subtotal),
        },
        "uninterruptible": {
            "kwh": _display_number(uninterruptible_kwh),
            "rate": _display_number(rate_uninterruptible),
            "subtotal": _display_number(uninterruptible_subtotal),
        },
        "total": _display_number(total_price),
    }

    return PurchasePriceResult(total_price=total_price, breakdown=breakdown)


def get_rates_from_pricing_config(db: Session) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
    """Reads all current cash rates (in Toman per kWh) from pricing_config."""
    def _get_rate(key: str) -> Decimal:
        row = db.scalar(select(PricingConfig).where(PricingConfig.key == key))
        if row is None:
            raise PricingConfigMissingError(f"Missing pricing_config row: {key}")
        return Decimal(str(row.value["rate"]))

    return (
        _get_rate(RATE_KEYS["off_peak"]),
        _get_rate(RATE_KEYS["mid_peak"]),
        _get_rate(RATE_KEYS["peak"]),
        _get_rate(RATE_KEYS["green"]),
        _get_rate(RATE_KEYS["uninterruptible"]),
    )
def get_rates_updated_at(db: Session) -> datetime:
    """Returns the latest update time among all purchase pricing rows."""
    rows = db.scalars(
        select(PricingConfig).where(
            PricingConfig.key.in_(RATE_KEYS.values())
        )
    ).all()

    if len(rows) != len(RATE_KEYS):
        raise PricingConfigMissingError("One or more pricing_config rows are missing.")

    return max(row.updated_at for row in rows)

def get_credit_rates_from_pricing_config(db: Session) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
    """Reads all current credit rates (in Toman per kWh) from pricing_config."""
    def _get_rate(key: str) -> Decimal:
        row = db.scalar(select(PricingConfig).where(PricingConfig.key == key))
        if row is None:
            raise PricingConfigMissingError(f"Missing pricing_config row: {key}")
        value = row.value
        if key in {RATE_KEYS["green"], RATE_KEYS["uninterruptible"]}:
            return Decimal(str(value["rate"]))
        return Decimal(str(value["credit_rate"]))

    return (
        _get_rate(RATE_KEYS["off_peak"]),
        _get_rate(RATE_KEYS["mid_peak"]),
        _get_rate(RATE_KEYS["peak"]),
        _get_rate(RATE_KEYS["green"]),
        _get_rate(RATE_KEYS["uninterruptible"]),
    )


def calculate_purchase_quotes(
    off_peak_kwh: Decimal,
    mid_peak_kwh: Decimal,
    peak_kwh: Decimal,
    green_kwh: Decimal,
    uninterruptible_kwh: Decimal,
    cash_rates: tuple[Decimal, Decimal, Decimal, Decimal, Decimal],
    credit_rates: tuple[Decimal, Decimal, Decimal, Decimal, Decimal],
) -> dict[str, PurchasePriceResult]:
    return {
        "cash": calculate_purchase_price(
            off_peak_kwh,
            mid_peak_kwh,
            peak_kwh,
            green_kwh,
            uninterruptible_kwh,
            *cash_rates,
        ),
        "credit": calculate_purchase_price(
            off_peak_kwh,
            mid_peak_kwh,
            peak_kwh,
            green_kwh,
            uninterruptible_kwh,
            *credit_rates,
        ),
    }


def calculate_purchase_quotes_from_pricing_config(
    db: Session,
    off_peak_kwh: Decimal,
    mid_peak_kwh: Decimal,
    peak_kwh: Decimal,
    green_kwh: Decimal,
    uninterruptible_kwh: Decimal,
) -> dict[str, PurchasePriceResult]:
    cash_rates = get_rates_from_pricing_config(db)
    credit_rates = get_credit_rates_from_pricing_config(db)
    return calculate_purchase_quotes(
        off_peak_kwh,
        mid_peak_kwh,
        peak_kwh,
        green_kwh,
        uninterruptible_kwh,
        cash_rates,
        credit_rates,
    )