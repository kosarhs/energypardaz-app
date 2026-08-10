"""
Unit tests for Zarinpal's base-URL config resolution
(`app.modules.integrations.payment_gateway.config`) - config/URL resolution
only, no network calls and no payment request/verify logic. See
`test_zarinpal_payment_gateway.py` for the mocked payment-request-creation
test (step 2).
"""

import pytest

from app.core.config import settings
from app.modules.integrations.payment_gateway.config import (
    get_zarinpal_merchant_id,
    get_zarinpal_mode,
    resolve_zarinpal_urls,
)


def test_resolve_zarinpal_urls_sandbox_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY_MODE", "sandbox")

    urls = resolve_zarinpal_urls()

    assert urls.request_url == "https://sandbox.zarinpal.com/pg/v4/payment/request.json"
    assert urls.verify_url == "https://sandbox.zarinpal.com/pg/v4/payment/verify.json"
    assert urls.startpay_base_url == "https://sandbox.zarinpal.com/pg/StartPay"


def test_resolve_zarinpal_urls_production_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY_MODE", "production")

    urls = resolve_zarinpal_urls()

    assert urls.request_url == "https://api.zarinpal.com/pg/v4/payment/request.json"
    assert urls.verify_url == "https://api.zarinpal.com/pg/v4/payment/verify.json"
    # Zarinpal's StartPay page has always lived on a different subdomain
    # than the REST API itself, even in production - not a typo.
    assert urls.startpay_base_url == "https://payment.zarinpal.com/pg/StartPay"


def test_resolve_zarinpal_urls_is_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY_MODE", "Sandbox")

    assert resolve_zarinpal_urls().request_url.startswith("https://sandbox.zarinpal.com")


def test_resolve_zarinpal_urls_rejects_an_invalid_mode() -> None:
    with pytest.raises(ValueError, match="sandbox"):
        resolve_zarinpal_urls("staging")


def test_get_zarinpal_mode_defaults_to_sandbox_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY_MODE", "")

    assert get_zarinpal_mode() == "sandbox"


def test_get_zarinpal_merchant_id_reads_and_trims_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY_MERCHANT_ID", "  ebb800df-4100-4a66-945a-fde184a26f2d  ")

    assert get_zarinpal_merchant_id() == "ebb800df-4100-4a66-945a-fde184a26f2d"
