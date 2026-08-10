"""
Tests for the fixes made during the 2026-08-10 security review (see
changelog.md). Each test pins down exactly the vulnerability that was
found, so a regression here means the vulnerability came back:

1. The DEV/TEST-ONLY mock payment-resolution endpoints
   (`purchase`/`wallet` mock-confirm/mock-callback) must be unreachable
   (404) once a real payment gateway is configured or in production -
   they previously had NO environment gate at all, letting any
   authenticated user fraudulently resolve their OWN pending payment
   without ever paying.
2. `validate_jwt_secret_config()` must refuse to start in production with
   a missing/default/too-short JWT_SECRET.

OTP/password-reset brute-force rate limiting is covered in test_auth.py
instead, next to the other auth rate-limit tests.
"""

import pytest

from app.core.config import settings
from app.core.security import JwtConfigError, validate_jwt_secret_config
from fastapi.testclient import TestClient


def _create_and_pay_order(api: TestClient, headers: dict) -> str:
    created = api.post(
        "/purchase/orders",
        json={
            "off_peak_kwh": 3,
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


def test_mock_confirm_payment_is_blocked_once_a_real_gateway_is_configured(
    api: TestClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    order_id = _create_and_pay_order(api, auth_headers)

    monkeypatch.setattr(settings, "PAYMENT_GATEWAY", "zarinpal")
    r = api.post(f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "paid"}, headers=auth_headers)
    assert r.status_code == 404

    # Definitely NOT marked paid via this blocked backdoor.
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY", "")
    fetched = api.get(f"/purchase/orders/{order_id}", headers=auth_headers)
    assert fetched.json()["status"] == "pending_payment"


def test_mock_confirm_payment_is_blocked_in_production(
    api: TestClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    order_id = _create_and_pay_order(api, auth_headers)

    monkeypatch.setattr(settings, "ENV", "production")
    r = api.post(f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "paid"}, headers=auth_headers)
    assert r.status_code == 404


def test_mock_wallet_callback_is_blocked_once_a_real_gateway_is_configured(
    api: TestClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": "50000"}, headers=auth_headers)
    txn_id = deposit.json()["transaction"]["id"]

    monkeypatch.setattr(settings, "PAYMENT_GATEWAY", "zarinpal")
    r = api.post(f"/wallet/transactions/{txn_id}/mock-callback", json={"status": "success"}, headers=auth_headers)
    assert r.status_code == 404

    # Definitely NOT credited via this blocked backdoor.
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY", "")
    wallet = api.get("/wallet", headers=auth_headers)
    assert wallet.json()["balance"] == "0.00"


def test_mock_wallet_callback_is_blocked_in_production(
    api: TestClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": "50000"}, headers=auth_headers)
    txn_id = deposit.json()["transaction"]["id"]

    monkeypatch.setattr(settings, "ENV", "production")
    r = api.post(f"/wallet/transactions/{txn_id}/mock-callback", json={"status": "success"}, headers=auth_headers)
    assert r.status_code == 404


def test_mock_endpoints_still_work_normally_in_local_dev(api: TestClient, auth_headers: dict) -> None:
    """Sanity check: the block must NOT fire under the default test/dev config (mock gateway, ENV=development)."""
    order_id = _create_and_pay_order(api, auth_headers)
    r = api.post(f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "paid"}, headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "paid"


def test_validate_jwt_secret_config_rejects_default_placeholder_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "JWT_SECRET", "change-me")

    with pytest.raises(JwtConfigError, match="JWT_SECRET"):
        validate_jwt_secret_config()


def test_validate_jwt_secret_config_rejects_a_too_short_secret_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "JWT_SECRET", "short-secret")

    with pytest.raises(JwtConfigError):
        validate_jwt_secret_config()


def test_validate_jwt_secret_config_rejects_an_empty_secret_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "JWT_SECRET", "")

    with pytest.raises(JwtConfigError):
        validate_jwt_secret_config()


def test_validate_jwt_secret_config_passes_with_a_strong_secret_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "JWT_SECRET", "a" * 40)

    validate_jwt_secret_config()  # must not raise


def test_validate_jwt_secret_config_does_not_raise_for_the_default_outside_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ENV", "development")
    monkeypatch.setattr(settings, "JWT_SECRET", "change-me")

    validate_jwt_secret_config()  # only warns, never raises outside production
