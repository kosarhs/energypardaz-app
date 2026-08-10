"""
Real post-payment verification tests for BOTH the `purchase` (order) and
`wallet` (deposit) flows - covers the shared "verify-then-resolve"
behavior: server-to-server gateway verification, idempotency (calling
verify twice for the same Authority never double-resolves anything),
Authority-mismatch rejection, ownership, and a real-gateway-reports-
failure case.

Most tests here run under the default MockPaymentGateway (always
"verifies" successfully, since the interesting behavior under test is the
ROUTER's own state machine, not Zarinpal's HTTP response) - see
test_zarinpal_payment_gateway.py for the mocked-HTTP request-creation
tests, and `test_verify_order_payment_marks_failed_when_gateway_rejects_it`
below for a forced zarinpal-mode failure case.
"""

from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.modules.integrations.payment_gateway import zarinpal as zarinpal_module

_FAKE_MERCHANT_ID = "ebb800df-4100-4a66-945a-fde184a26f2d"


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


def _authority_for_order(api: TestClient, headers: dict, order_id: str) -> str:
    transactions = api.get("/transactions", headers=headers).json()
    matching = next(t for t in transactions if t["related_id"] == order_id)
    return matching["gateway_ref"]


# ---------------------------------------------------------------- orders --


def test_verify_order_payment_marks_paid_and_credits_the_audit_row(api: TestClient, auth_headers: dict) -> None:
    order_id = _create_and_pay_order(api, auth_headers, kwh=4)
    authority = _authority_for_order(api, auth_headers, order_id)

    r = api.post(f"/purchase/orders/{order_id}/verify-payment", json={"authority": authority}, headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verified"] is True
    assert body["order"]["status"] == "paid"
    assert body["order"]["paid_at"] is not None

    transactions = api.get("/transactions", params={"status": "success"}, headers=auth_headers)
    assert any(t["related_id"] == order_id for t in transactions.json())


def test_verify_order_payment_is_idempotent(api: TestClient, auth_headers: dict) -> None:
    order_id = _create_and_pay_order(api, auth_headers)
    authority = _authority_for_order(api, auth_headers, order_id)

    first = api.post(f"/purchase/orders/{order_id}/verify-payment", json={"authority": authority}, headers=auth_headers)
    assert first.status_code == 200
    first_paid_at = first.json()["order"]["paid_at"]

    # Simulates a page refresh / duplicate callback firing twice for the
    # exact same Authority - must NOT re-stamp paid_at or send a second
    # success notification/credit.
    second = api.post(f"/purchase/orders/{order_id}/verify-payment", json={"authority": authority}, headers=auth_headers)
    assert second.status_code == 200
    assert second.json()["verified"] is True
    assert second.json()["order"]["status"] == "paid"
    assert second.json()["order"]["paid_at"] == first_paid_at


def test_verify_order_payment_rejects_mismatched_authority(api: TestClient, auth_headers: dict) -> None:
    order_id = _create_and_pay_order(api, auth_headers)

    r = api.post(
        f"/purchase/orders/{order_id}/verify-payment",
        json={"authority": "SOME-OTHER-AUTHORITY-NEVER-ISSUED"},
        headers=auth_headers,
    )
    assert r.status_code == 400

    fetched = api.get(f"/purchase/orders/{order_id}", headers=auth_headers)
    assert fetched.json()["status"] == "pending_payment"  # untouched


def test_verify_order_payment_requires_ownership(api: TestClient, auth_headers: dict, auth_headers_b: dict) -> None:
    order_id = _create_and_pay_order(api, auth_headers)
    authority = _authority_for_order(api, auth_headers, order_id)

    r = api.post(f"/purchase/orders/{order_id}/verify-payment", json={"authority": authority}, headers=auth_headers_b)
    assert r.status_code == 404


def test_verify_order_payment_marks_failed_when_gateway_rejects_it(
    api: TestClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Forces real zarinpal mode (mocking the HTTP calls) to prove a genuine gateway-reported failure - not just a client-supplied Status=NOK - is what marks the order failed."""
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY", "zarinpal")
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY_MODE", "sandbox")
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY_MERCHANT_ID", _FAKE_MERCHANT_ID)

    authority = "S00000000000000000000000000000cancel1"
    monkeypatch.setattr(
        zarinpal_module.httpx,
        "post",
        lambda url, json, timeout: httpx.Response(
            200,
            json={"data": {"code": 100, "authority": authority, "message": "Success"}, "errors": []},
            request=httpx.Request("POST", url),
        ),
    )
    order_id = _create_and_pay_order(api, auth_headers, kwh=2)

    # The user cancelled on Zarinpal's page - the verify call itself
    # reports the transaction was never actually paid for (code != 100/101).
    monkeypatch.setattr(
        zarinpal_module.httpx,
        "post",
        lambda url, json, timeout: httpx.Response(
            200,
            json={"data": [], "errors": {"message": "Transaction was reversed/cancelled by the user.", "code": -22}},
            request=httpx.Request("POST", url),
        ),
    )

    r = api.post(f"/purchase/orders/{order_id}/verify-payment", json={"authority": authority}, headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verified"] is False
    assert body["order"]["status"] == "failed"
    assert body["order"]["paid_at"] is None

    transactions = api.get("/transactions", params={"status": "failed"}, headers=auth_headers)
    assert any(t["related_id"] == order_id for t in transactions.json())


# ---------------------------------------------------------------- wallet --


def test_verify_wallet_deposit_credits_the_exact_amount(api: TestClient, auth_headers: dict) -> None:
    before = Decimal(api.get("/wallet", headers=auth_headers).json()["balance"])
    deposit = api.post("/wallet/deposit", json={"amount": "20000"}, headers=auth_headers)
    txn_id = deposit.json()["transaction"]["id"]
    authority = deposit.json()["transaction"]["gateway_ref"]

    r = api.post(f"/wallet/transactions/{txn_id}/verify-payment", json={"authority": authority}, headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verified"] is True
    assert body["transaction"]["status"] == "success"
    assert Decimal(body["wallet"]["balance"]) == before + Decimal("20000")


def test_verify_wallet_deposit_is_idempotent_and_never_double_credits(api: TestClient, auth_headers: dict) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": "20000"}, headers=auth_headers)
    txn_id = deposit.json()["transaction"]["id"]
    authority = deposit.json()["transaction"]["gateway_ref"]

    first = api.post(f"/wallet/transactions/{txn_id}/verify-payment", json={"authority": authority}, headers=auth_headers)
    assert first.status_code == 200
    balance_after_first = Decimal(first.json()["wallet"]["balance"])

    second = api.post(f"/wallet/transactions/{txn_id}/verify-payment", json={"authority": authority}, headers=auth_headers)
    assert second.status_code == 200
    assert second.json()["verified"] is True
    assert Decimal(second.json()["wallet"]["balance"]) == balance_after_first  # NOT credited a second time


def test_verify_wallet_deposit_rejects_mismatched_authority(api: TestClient, auth_headers: dict) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": "20000"}, headers=auth_headers)
    txn_id = deposit.json()["transaction"]["id"]

    r = api.post(f"/wallet/transactions/{txn_id}/verify-payment", json={"authority": "WRONG-AUTHORITY"}, headers=auth_headers)
    assert r.status_code == 400

    txns = api.get("/wallet/transactions", headers=auth_headers).json()
    matching = next(t for t in txns if t["id"] == txn_id)
    assert matching["status"] == "pending"  # untouched


def test_verify_wallet_deposit_requires_ownership(api: TestClient, auth_headers: dict, auth_headers_b: dict) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": "20000"}, headers=auth_headers)
    txn_id = deposit.json()["transaction"]["id"]
    authority = deposit.json()["transaction"]["gateway_ref"]

    r = api.post(f"/wallet/transactions/{txn_id}/verify-payment", json={"authority": authority}, headers=auth_headers_b)
    assert r.status_code == 404


def test_cannot_verify_a_withdrawal_transaction(api: TestClient, auth_headers: dict) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": "50000"}, headers=auth_headers)
    txn_id = deposit.json()["transaction"]["id"]
    api.post(f"/wallet/transactions/{txn_id}/mock-callback", json={"status": "success"}, headers=auth_headers)

    withdraw = api.post("/wallet/withdraw", json={"amount": "10000"}, headers=auth_headers)
    withdraw_txn_id = withdraw.json()["transaction"]["id"]

    r = api.post(
        f"/wallet/transactions/{withdraw_txn_id}/verify-payment", json={"authority": "N/A"}, headers=auth_headers
    )
    assert r.status_code == 400
