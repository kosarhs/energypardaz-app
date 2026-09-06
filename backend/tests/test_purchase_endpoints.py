"""
Endpoint tests for the `purchase` module - spec §7 ("Purchase"). The pure
pricing-math unit tests live in test_purchase_pricing.py; these exercise
the real HTTP endpoints (auth, ownership, order lifecycle) end to end.
"""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.modules.integrations.payment_gateway import zarinpal as zarinpal_module


def test_quote_with_10_10_10_kwh_equals_exactly_13500_toman(api: TestClient, auth_headers: dict) -> None:
    r = api.post(
        "/purchase/quote",
        json={"off_peak_kwh": 10, "mid_peak_kwh": 10, "peak_kwh": 10},
        headers=auth_headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["total_price"] == "13500.00"
    assert body["pricing_breakdown"] == {
        "off_peak": {"kwh": 10, "rate": 300, "subtotal": 3000},
        "mid_peak": {"kwh": 10, "rate": 450, "subtotal": 4500},
        "peak": {"kwh": 10, "rate": 600, "subtotal": 6000},
        "total": 13500,
    }


def test_quote_rejects_all_zero_consumption(api: TestClient, auth_headers: dict) -> None:
    r = api.post(
        "/purchase/quote",
        json={"off_peak_kwh": 0, "mid_peak_kwh": 0, "peak_kwh": 0},
        headers=auth_headers,
    )
    assert r.status_code == 422


def test_create_order_list_and_fetch_it(api: TestClient, auth_headers: dict) -> None:
    created = api.post(
        "/purchase/orders",
        json={
            "off_peak_kwh": 5,
            "mid_peak_kwh": 0,
            "peak_kwh": 0,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
        headers=auth_headers,
    )
    assert created.status_code == 201
    order = created.json()
    assert order["total_price"] == "1500.00"  # 5 * 300
    assert order["status"] == "draft"

    listed = api.get("/purchase/orders", headers=auth_headers)
    assert any(o["id"] == order["id"] for o in listed.json())

    fetched = api.get(f"/purchase/orders/{order['id']}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["total_price"] == "1500.00"


def test_cannot_fetch_another_users_order(api: TestClient, auth_headers: dict, auth_headers_b: dict) -> None:
    created = api.post(
        "/purchase/orders",
        json={
            "off_peak_kwh": 1,
            "mid_peak_kwh": 0,
            "peak_kwh": 0,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
        headers=auth_headers,
    )
    order_id = created.json()["id"]

    r = api.get(f"/purchase/orders/{order_id}", headers=auth_headers_b)
    assert r.status_code == 404


def test_pay_order_transitions_status_and_resumes_pending_without_new_transaction(
    api: TestClient, auth_headers: dict
) -> None:
    created = api.post(
        "/purchase/orders",
        json={
            "off_peak_kwh": 2,
            "mid_peak_kwh": 0,
            "peak_kwh": 0,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
        headers=auth_headers,
    )
    order_id = created.json()["id"]

    pay = api.post(f"/purchase/orders/{order_id}/pay", headers=auth_headers)
    assert pay.status_code == 200
    assert pay.json()["redirect_url"].startswith("https://")

    fetched = api.get(f"/purchase/orders/{order_id}", headers=auth_headers)
    assert fetched.json()["status"] == "pending_payment"

    resume = api.post(f"/purchase/orders/{order_id}/pay", headers=auth_headers)
    assert resume.status_code == 200
    assert resume.json()["redirect_url"] == pay.json()["redirect_url"]

    txns = [t for t in api.get("/transactions", headers=auth_headers).json() if t["related_id"] == order_id]
    assert len(txns) == 1
    assert txns[0]["status"] == "pending"


def test_pay_order_reverts_to_failed_and_returns_502_when_gateway_rejects_the_request(
    api: TestClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Mirrors test_wallet_deposit_surfaces_a_friendly_error_when_zarinpal_rejects_the_request
    in test_zarinpal_payment_gateway.py - forces real zarinpal mode (mocking
    the outgoing HTTP call, no real network/credit used) so
    gateway.create_payment_redirect() actually raises PaymentGatewayError,
    proving pay_order() catches it exactly like wallet's deposit() does
    (bug fix: it previously crashed with a raw 500), AND reverts the order
    back out of `pending_payment` - which it had already been marked as,
    right before the gateway call - instead of leaving it stuck there
    forever with no way to retry.
    """
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY", "zarinpal")
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY_MODE", "sandbox")
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY_MERCHANT_ID", "ebb800df-4100-4a66-945a-fde184a26f2d")

    def fake_post(url: str, *, json: dict, timeout: float) -> httpx.Response:
        return httpx.Response(
            200,
            json={"data": [], "errors": {"message": "merchant_id is invalid.", "code": -74}},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(zarinpal_module.httpx, "post", fake_post)

    created = api.post(
        "/purchase/orders",
        json={
            "off_peak_kwh": 2,
            "mid_peak_kwh": 0,
            "peak_kwh": 0,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
        headers=auth_headers,
    )
    order_id = created.json()["id"]

    pay = api.post(f"/purchase/orders/{order_id}/pay", headers=auth_headers)
    assert pay.status_code == 502, pay.text
    assert pay.json()["detail"] == "Unable to start the payment. Please try again in a moment."

    fetched = api.get(f"/purchase/orders/{order_id}", headers=auth_headers)
    assert fetched.json()["status"] == "failed"  # NOT stuck in pending_payment

    # `failed` is already an allowed status to resubmit for payment from -
    # confirm the order is genuinely retryable, not just reverted in name.
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY", "")
    retry = api.post(f"/purchase/orders/{order_id}/pay", headers=auth_headers)
    assert retry.status_code == 200, retry.text


def _create_and_pay_order(api: TestClient, headers: dict, kwh: int = 3) -> str:
    created = api.post(
        "/purchase/orders",
        json={
            "off_peak_kwh": kwh,
            "mid_peak_kwh": 0,
            "peak_kwh": 0,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
        headers=headers,
    )
    order_id = created.json()["id"]
    api.post(f"/purchase/orders/{order_id}/pay", headers=headers)
    return order_id


def test_mock_confirm_payment_paid_sets_paid_at_and_resolves_transaction(api: TestClient, auth_headers: dict) -> None:
    order_id = _create_and_pay_order(api, auth_headers, kwh=4)  # 4 * 300 = 1200 Toman

    confirm = api.post(
        f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "paid"}, headers=auth_headers
    )
    assert confirm.status_code == 200
    body = confirm.json()
    assert body["status"] == "paid"
    assert body["paid_at"] is not None

    transactions = api.get("/transactions", params={"status": "success"}, headers=auth_headers)
    assert any(t["related_id"] == order_id for t in transactions.json())


def test_mock_confirm_payment_failed_leaves_paid_at_null(api: TestClient, auth_headers: dict) -> None:
    order_id = _create_and_pay_order(api, auth_headers)

    confirm = api.post(
        f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "failed"}, headers=auth_headers
    )
    assert confirm.status_code == 200
    assert confirm.json()["status"] == "failed"
    assert confirm.json()["paid_at"] is None

    transactions = api.get("/transactions", params={"status": "failed"}, headers=auth_headers)
    assert any(t["related_id"] == order_id for t in transactions.json())


def test_cannot_confirm_payment_on_a_draft_order(api: TestClient, auth_headers: dict) -> None:
    created = api.post(
        "/purchase/orders",
        json={"off_peak_kwh": 1, "mid_peak_kwh": 0, "peak_kwh": 0, "period_start": "2026-07-01", "period_end": "2026-07-31"},
        headers=auth_headers,
    )
    order_id = created.json()["id"]

    confirm = api.post(f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "paid"}, headers=auth_headers)
    assert confirm.status_code == 409


def test_cannot_confirm_payment_twice(api: TestClient, auth_headers: dict) -> None:
    order_id = _create_and_pay_order(api, auth_headers)
    api.post(f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "paid"}, headers=auth_headers)

    second = api.post(f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "paid"}, headers=auth_headers)
    assert second.status_code == 409


def test_cannot_confirm_another_users_order_payment(api: TestClient, auth_headers: dict, auth_headers_b: dict) -> None:
    order_id = _create_and_pay_order(api, auth_headers)

    confirm = api.post(
        f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "paid"}, headers=auth_headers_b
    )
    assert confirm.status_code == 404


def test_cancel_pending_payment_is_idempotent_and_marks_transaction_failed(
    api: TestClient, auth_headers: dict
) -> None:
    order_id = _create_and_pay_order(api, auth_headers)

    cancelled = api.post(f"/purchase/orders/{order_id}/cancel", headers=auth_headers)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"

    again = api.post(f"/purchase/orders/{order_id}/cancel", headers=auth_headers)
    assert again.status_code == 200
    assert again.json()["status"] == "cancelled"

    txns = [t for t in api.get("/transactions", headers=auth_headers).json() if t["related_id"] == order_id]
    assert txns
    assert txns[0]["status"] == "failed"

    pay = api.post(f"/purchase/orders/{order_id}/pay", headers=auth_headers)
    assert pay.status_code == 409


def test_cancel_rejects_draft_failed_and_paid(api: TestClient, auth_headers: dict) -> None:
    draft = api.post(
        "/purchase/orders",
        json={
            "off_peak_kwh": 1,
            "mid_peak_kwh": 0,
            "peak_kwh": 0,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
        headers=auth_headers,
    )
    draft_id = draft.json()["id"]
    assert api.post(f"/purchase/orders/{draft_id}/cancel", headers=auth_headers).status_code == 409

    pending_id = _create_and_pay_order(api, auth_headers)
    api.post(f"/purchase/orders/{pending_id}/mock-confirm-payment", json={"status": "failed"}, headers=auth_headers)
    assert api.get(f"/purchase/orders/{pending_id}", headers=auth_headers).json()["status"] == "failed"
    assert api.post(f"/purchase/orders/{pending_id}/cancel", headers=auth_headers).status_code == 409

    paid_id = _create_and_pay_order(api, auth_headers)
    api.post(f"/purchase/orders/{paid_id}/mock-confirm-payment", json={"status": "paid"}, headers=auth_headers)
    assert api.post(f"/purchase/orders/{paid_id}/cancel", headers=auth_headers).status_code == 409
    assert api.post(f"/purchase/orders/{paid_id}/pay", headers=auth_headers).status_code == 409


def test_cancel_requires_ownership(api: TestClient, auth_headers: dict, auth_headers_b: dict) -> None:
    order_id = _create_and_pay_order(api, auth_headers)
    assert api.post(f"/purchase/orders/{order_id}/cancel", headers=auth_headers_b).status_code == 404


def test_failed_retry_records_new_attempt_and_verify_uses_latest_authority(
    api: TestClient, auth_headers: dict
) -> None:
    order_id = _create_and_pay_order(api, auth_headers)
    first_ref = next(
        t["gateway_ref"] for t in api.get("/transactions", headers=auth_headers).json() if t["related_id"] == order_id
    )
    api.post(f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "failed"}, headers=auth_headers)

    retry = api.post(f"/purchase/orders/{order_id}/pay", headers=auth_headers)
    assert retry.status_code == 200
    assert api.get(f"/purchase/orders/{order_id}", headers=auth_headers).json()["status"] == "pending_payment"

    txns = [t for t in api.get("/transactions", headers=auth_headers).json() if t["related_id"] == order_id]
    assert len(txns) == 2
    latest = max(txns, key=lambda t: t["created_at"])
    assert latest["gateway_ref"] != first_ref
    assert latest["status"] == "pending"

    verified = api.post(
        f"/purchase/orders/{order_id}/verify-payment",
        json={"authority": latest["gateway_ref"]},
        headers=auth_headers,
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["verified"] is True
    assert verified.json()["order"]["status"] == "paid"

    stale = api.post(
        f"/purchase/orders/{order_id}/verify-payment",
        json={"authority": first_ref},
        headers=auth_headers,
    )
    assert stale.status_code == 200
    assert stale.json()["order"]["status"] == "paid"
