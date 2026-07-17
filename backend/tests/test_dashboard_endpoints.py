"""
Endpoint tests for the `dashboard` module - spec §7 ("Dashboard").

Covers: zero-state for a brand-new user, the exact numeric result of a
full paid-order flow (so the "savings" definition is pinned down with a
real number, not just "it runs"), that unpaid orders don't count, wallet
balance reflecting a real deposit, open-ticket counting, and auth
enforcement.
"""

from datetime import datetime, timezone
from decimal import Decimal

from fastapi.testclient import TestClient


def _current_period() -> str:
    now = datetime.now(timezone.utc)
    return f"{now.year:04d}-{now.month:02d}"


def test_summary_for_brand_new_user_is_all_zero(api: TestClient, auth_headers: dict):
    r = api.get("/dashboard/summary", headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert Decimal(body["monthly_savings"]) == 0
    assert Decimal(body["cumulative_savings"]) == 0
    assert Decimal(body["wallet_balance"]) == 0
    assert body["open_ticket_count"] == 0


def test_consumption_and_payment_history_default_zero_for_new_user(api: TestClient, auth_headers: dict):
    r = api.get("/dashboard/consumption-history?months=3", headers=auth_headers)
    assert r.status_code == 200, r.text
    points = r.json()
    assert len(points) == 3
    assert points[-1]["period"] == _current_period()
    for p in points:
        assert Decimal(p["off_peak_kwh"]) == 0
        assert Decimal(p["mid_peak_kwh"]) == 0
        assert Decimal(p["peak_kwh"]) == 0
        assert Decimal(p["total_kwh"]) == 0

    r2 = api.get("/dashboard/payment-history?months=3", headers=auth_headers)
    assert r2.status_code == 200, r2.text
    pay_points = r2.json()
    assert len(pay_points) == 3
    for p in pay_points:
        assert Decimal(p["total_amount"]) == 0


def _create_and_pay_order(api: TestClient, auth_headers: dict) -> dict:
    create = api.post(
        "/purchase/orders",
        headers=auth_headers,
        json={
            "off_peak_kwh": "10",
            "mid_peak_kwh": "10",
            "peak_kwh": "10",
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
    )
    assert create.status_code == 201, create.text
    order = create.json()

    pay = api.post(f"/purchase/orders/{order['id']}/pay", headers=auth_headers)
    assert pay.status_code == 200, pay.text

    confirm = api.post(
        f"/purchase/orders/{order['id']}/mock-confirm-payment",
        headers=auth_headers,
        json={"status": "paid"},
    )
    assert confirm.status_code == 200, confirm.text
    return confirm.json()


def test_paid_order_updates_summary_with_exact_expected_numbers(api: TestClient, auth_headers: dict):
    """
    10 off-peak + 10 mid-peak + 10 peak kWh at the seeded rates
    (300/450/600 Toman/kWh) -> calculated_price = 13,500 Toman (same math
    already verified for the purchase module). Savings, per this module's
    documented definition, is (total_kwh * peak_rate) - calculated_price
    = (30 * 600) - 13,500 = 18,000 - 13,500 = 4,500 Toman.
    """
    order = _create_and_pay_order(api, auth_headers)
    assert Decimal(order["total_price"]) == Decimal("13500")

    r = api.get("/dashboard/summary", headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert Decimal(body["monthly_savings"]) == Decimal("4500")
    assert Decimal(body["cumulative_savings"]) == Decimal("4500")

    r2 = api.get("/dashboard/consumption-history?months=1", headers=auth_headers)
    points = r2.json()
    assert len(points) == 1
    assert points[0]["period"] == _current_period()
    assert Decimal(points[0]["off_peak_kwh"]) == Decimal("10")
    assert Decimal(points[0]["mid_peak_kwh"]) == Decimal("10")
    assert Decimal(points[0]["peak_kwh"]) == Decimal("10")
    assert Decimal(points[0]["total_kwh"]) == Decimal("30")

    r3 = api.get("/dashboard/payment-history?months=1", headers=auth_headers)
    pay_points = r3.json()
    assert len(pay_points) == 1
    assert Decimal(pay_points[0]["total_amount"]) == Decimal("13500")


def test_unpaid_order_does_not_affect_savings_or_consumption(api: TestClient, auth_headers: dict):
    create = api.post(
        "/purchase/orders",
        headers=auth_headers,
        json={
            "off_peak_kwh": "5",
            "mid_peak_kwh": "0",
            "peak_kwh": "0",
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
    )
    assert create.status_code == 201, create.text
    # Left as `draft` - never paid.

    r = api.get("/dashboard/summary", headers=auth_headers)
    body = r.json()
    assert Decimal(body["monthly_savings"]) == 0
    assert Decimal(body["cumulative_savings"]) == 0

    r2 = api.get("/dashboard/consumption-history?months=1", headers=auth_headers)
    assert Decimal(r2.json()[0]["total_kwh"]) == 0


def test_failed_payment_does_not_count_as_paid(api: TestClient, auth_headers: dict):
    create = api.post(
        "/purchase/orders",
        headers=auth_headers,
        json={
            "off_peak_kwh": "1",
            "mid_peak_kwh": "0",
            "peak_kwh": "0",
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
    )
    order = create.json()
    api.post(f"/purchase/orders/{order['id']}/pay", headers=auth_headers)
    confirm = api.post(
        f"/purchase/orders/{order['id']}/mock-confirm-payment",
        headers=auth_headers,
        json={"status": "failed"},
    )
    assert confirm.status_code == 200, confirm.text

    r = api.get("/dashboard/summary", headers=auth_headers)
    body = r.json()
    assert Decimal(body["monthly_savings"]) == 0
    assert Decimal(body["cumulative_savings"]) == 0

    r2 = api.get("/dashboard/payment-history?months=1", headers=auth_headers)
    assert Decimal(r2.json()[0]["total_amount"]) == 0


def test_wallet_balance_reflects_successful_deposit(api: TestClient, auth_headers: dict):
    deposit = api.post("/wallet/deposit", headers=auth_headers, json={"amount": "50000"})
    assert deposit.status_code == 201, deposit.text
    txn_id = deposit.json()["transaction"]["id"]

    callback = api.post(
        f"/wallet/transactions/{txn_id}/mock-callback",
        headers=auth_headers,
        json={"status": "success"},
    )
    assert callback.status_code == 200, callback.text

    r = api.get("/dashboard/summary", headers=auth_headers)
    assert Decimal(r.json()["wallet_balance"]) == Decimal("50000")


def test_open_ticket_count_excludes_closed_tickets(api: TestClient, auth_headers: dict, super_admin_headers: dict):
    t1 = api.post(
        "/tickets",
        headers=auth_headers,
        json={"subject": "مشکل ۱", "category": "billing", "message": "توضیحات مشکل اول"},
    )
    assert t1.status_code == 201, t1.text
    t2 = api.post(
        "/tickets",
        headers=auth_headers,
        json={"subject": "مشکل ۲", "category": "billing", "message": "توضیحات مشکل دوم"},
    )
    assert t2.status_code == 201, t2.text

    r = api.get("/dashboard/summary", headers=auth_headers)
    assert r.json()["open_ticket_count"] == 2

    close = api.patch(
        f"/tickets/{t1.json()['id']}/status",
        headers=super_admin_headers,
        json={"status": "closed"},
    )
    assert close.status_code == 200, close.text

    r2 = api.get("/dashboard/summary", headers=auth_headers)
    assert r2.json()["open_ticket_count"] == 1


def test_dashboard_endpoints_require_authentication(api: TestClient):
    assert api.get("/dashboard/summary").status_code == 401
    assert api.get("/dashboard/consumption-history").status_code == 401
    assert api.get("/dashboard/payment-history").status_code == 401


def test_months_query_param_is_validated(api: TestClient, auth_headers: dict):
    assert api.get("/dashboard/consumption-history?months=0", headers=auth_headers).status_code == 422
    assert api.get("/dashboard/consumption-history?months=25", headers=auth_headers).status_code == 422
    assert api.get("/dashboard/payment-history?months=0", headers=auth_headers).status_code == 422


def test_summaries_are_scoped_to_the_caller_only(api: TestClient, auth_headers: dict, auth_headers_b: dict):
    """User B's paid order must never show up in user A's savings/history."""
    _create_and_pay_order(api, auth_headers_b)

    r = api.get("/dashboard/summary", headers=auth_headers)
    body = r.json()
    assert Decimal(body["monthly_savings"]) == 0
    assert Decimal(body["cumulative_savings"]) == 0
