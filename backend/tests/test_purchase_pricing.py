"""
Tests for the time-of-use pricing engine - see
app/modules/purchase/pricing.py.

`calculate_purchase_price` is a pure function (no database), so these tests
call it directly with fixed rates - no app/DB setup needed.
"""

from decimal import Decimal

from app.modules.purchase.pricing import calculate_purchase_price

RATE_OFF_PEAK = Decimal("300")
RATE_MID_PEAK = Decimal("450")
RATE_PEAK = Decimal("600")


def test_calculate_purchase_price_matches_expected_total() -> None:
    """10/10/10 kWh at 300/450/600 Toman per kWh must total exactly 13,500 Toman."""
    result = calculate_purchase_price(
        off_peak_kwh=Decimal("10"),
        mid_peak_kwh=Decimal("10"),
        peak_kwh=Decimal("10"),
        rate_off_peak=RATE_OFF_PEAK,
        rate_mid_peak=RATE_MID_PEAK,
        rate_peak=RATE_PEAK,
    )

    assert result.total_price == Decimal("13500.00")
    assert result.breakdown == {
        "off_peak": {"kwh": 10, "rate": 300, "subtotal": 3000},
        "mid_peak": {"kwh": 10, "rate": 450, "subtotal": 4500},
        "peak": {"kwh": 10, "rate": 600, "subtotal": 6000},
        "total": 13500,
    }


def test_calculate_purchase_price_ignores_zero_periods() -> None:
    """Only off_peak consumption should still price correctly with the other two at zero."""
    result = calculate_purchase_price(
        off_peak_kwh=Decimal("5"),
        mid_peak_kwh=Decimal("0"),
        peak_kwh=Decimal("0"),
        rate_off_peak=RATE_OFF_PEAK,
        rate_mid_peak=RATE_MID_PEAK,
        rate_peak=RATE_PEAK,
    )

    assert result.total_price == Decimal("1500.00")
    assert result.breakdown["total"] == 1500


def test_calculate_purchase_price_handles_fractional_kwh() -> None:
    """Fractional kWh must not introduce floating-point rounding errors."""
    result = calculate_purchase_price(
        off_peak_kwh=Decimal("1.5"),
        mid_peak_kwh=Decimal("0"),
        peak_kwh=Decimal("0"),
        rate_off_peak=RATE_OFF_PEAK,
        rate_mid_peak=RATE_MID_PEAK,
        rate_peak=RATE_PEAK,
    )

    assert result.total_price == Decimal("450.00")


def test_get_credit_rates_from_pricing_config_reads_credit_rates() -> None:
    from app.db.session import SessionLocal
    from app.modules.purchase.models import PricingConfig
    from app.modules.purchase.pricing import get_credit_rates_from_pricing_config

    db = SessionLocal()
    original_values = {}

    try:
        for key, cash_rate, credit_rate in (
            ("rate_off_peak", 300, 330),
            ("rate_mid_peak", 450, 495),
            ("rate_peak", 600, 660),
        ):
            row = db.query(PricingConfig).filter(PricingConfig.key == key).one()
            original_values[key] = row.value
            row.value = {
                "rate": cash_rate,
                "credit_rate": credit_rate,
                "unit": "toman_per_kwh",
            }

        db.commit()

        rates = get_credit_rates_from_pricing_config(db)

        assert rates == (
            Decimal("330"),
            Decimal("495"),
            Decimal("660"),
        )
    finally:
        for key, value in original_values.items():
            row = db.query(PricingConfig).filter(PricingConfig.key == key).one()
            row.value = value
        db.commit()
        db.close()

def test_calculate_purchase_quotes_returns_cash_and_credit() -> None:
    from app.modules.purchase.pricing import calculate_purchase_quotes

    result = calculate_purchase_quotes(
        off_peak_kwh=Decimal("10"),
        mid_peak_kwh=Decimal("10"),
        peak_kwh=Decimal("10"),
        cash_rates=(Decimal("300"), Decimal("450"), Decimal("600")),
        credit_rates=(Decimal("330"), Decimal("495"), Decimal("660")),
    )

    assert result["cash"].total_price == Decimal("13500.00")
    assert result["credit"].total_price == Decimal("14850.00")

def test_calculate_purchase_quotes_from_pricing_config_reads_both_modes() -> None:
    from app.db.session import SessionLocal
    from app.modules.purchase.models import PricingConfig
    from app.modules.purchase.pricing import calculate_purchase_quotes_from_pricing_config

    db = SessionLocal()
    original_values = {}

    try:
        for key, cash_rate, credit_rate in (
            ("rate_off_peak", 300, 330),
            ("rate_mid_peak", 450, 495),
            ("rate_peak", 600, 660),
        ):
            row = db.query(PricingConfig).filter(PricingConfig.key == key).one()
            original_values[key] = row.value
            row.value = {
                "rate": cash_rate,
                "credit_rate": credit_rate,
                "unit": "toman_per_kwh",
            }

        db.commit()

        result = calculate_purchase_quotes_from_pricing_config(
            db=db,
            off_peak_kwh=Decimal("10"),
            mid_peak_kwh=Decimal("10"),
            peak_kwh=Decimal("10"),
        )

        assert result["cash"].total_price == Decimal("13500.00")
        assert result["credit"].total_price == Decimal("14850.00")

    finally:
        for key, value in original_values.items():
            row = db.query(PricingConfig).filter(PricingConfig.key == key).one()
            row.value = value

        db.commit()
        db.close()
