"""
Zarinpal step 2: payment REQUEST creation only (not verify/callback, which
is a later step) - covers the WALLET DEPOSIT flow (`POST /wallet/deposit`).
Purchase orders keep using whatever `PAYMENT_GATEWAY` resolves to as well,
but wiring Zarinpal's real callback/verify into that flow is deliberately
out of scope for now.

These tests force `PAYMENT_GATEWAY=zarinpal` for their own duration only -
the rest of the suite defaults to the mock gateway (see conftest.py's
`_default_payment_gateway_is_mock`) - and mock the outgoing `httpx.post`
call, so no real network access or Zarinpal credit is used.
"""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.modules.integrations.payment_gateway import zarinpal as zarinpal_module

_FAKE_MERCHANT_ID = "ebb800df-4100-4a66-945a-fde184a26f2d"
_FAKE_AUTHORITY = "A00000000000000000000000000123456789"


def _fake_zarinpal_request_response(authority: str = _FAKE_AUTHORITY) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "data": {
                "code": 100,
                "message": "Success",
                "authority": authority,
                "fee_type": "Merchant",
                "fee": 1000,
            },
            "errors": [],
        },
        request=httpx.Request("POST", "https://sandbox.zarinpal.com/pg/v4/payment/request.json"),
    )


@pytest.fixture()
def zarinpal_sandbox(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY", "zarinpal")
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY_MODE", "sandbox")
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY_MERCHANT_ID", _FAKE_MERCHANT_ID)


def test_wallet_deposit_creates_zarinpal_authority_and_correct_redirect_url(
    api: TestClient,
    auth_headers: dict,
    zarinpal_sandbox: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict = {}

    def fake_post(url: str, *, json: dict, timeout: float) -> httpx.Response:
        captured["url"] = url
        captured["json"] = json
        return _fake_zarinpal_request_response()

    monkeypatch.setattr(zarinpal_module.httpx, "post", fake_post)

    r = api.post("/wallet/deposit", json={"amount": "50000"}, headers=auth_headers)
    assert r.status_code == 201, r.text
    body = r.json()

    # The outgoing request hit the real sandbox request endpoint, with our
    # merchant ID and the deposit amount - never a hardcoded/placeholder URL.
    assert captured["url"] == "https://sandbox.zarinpal.com/pg/v4/payment/request.json"
    assert captured["json"]["merchant_id"] == _FAKE_MERCHANT_ID
    assert captured["json"]["amount"] == 50000
    assert captured["json"]["currency"] == "IRT"
    assert "callback_url" in captured["json"]

    # The authority Zarinpal handed back is stored on the pending
    # wallet_transaction, and the StartPay redirect URL is built from it.
    assert body["redirect_url"] == f"https://sandbox.zarinpal.com/pg/StartPay/{_FAKE_AUTHORITY}"
    assert body["transaction"]["gateway_ref"] == _FAKE_AUTHORITY
    assert body["transaction"]["status"] == "pending"
    assert body["transaction"]["type"] == "deposit"


def test_wallet_deposit_surfaces_a_friendly_error_when_zarinpal_rejects_the_request(
    api: TestClient,
    auth_headers: dict,
    zarinpal_sandbox: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_post(url: str, *, json: dict, timeout: float) -> httpx.Response:
        return httpx.Response(
            200,
            json={"data": [], "errors": {"message": "merchant_id is invalid.", "code": -74}},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(zarinpal_module.httpx, "post", fake_post)

    r = api.post("/wallet/deposit", json={"amount": "50000"}, headers=auth_headers)

    assert r.status_code == 502, r.text
