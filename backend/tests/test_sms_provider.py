"""
Unit tests for the SMS provider factory and the real Kavenegar adapter.

These do NOT call the real Kavenegar API (that would cost real trial
credit and require network access) - `httpx.get` is monkeypatched to
return canned responses, exactly like Kavenegar's documented JSON shape at
https://kavenegar.com/rest.html.
"""

import httpx
import pytest

import app.modules.integrations.sms_provider as sms_provider_module
from app.modules.integrations.sms_provider.kavenegar import (
    KavenegarSmsProvider,
    SmsConfigError,
    SmsSendError,
    validate_kavenegar_config,
)
from app.modules.integrations.sms_provider.mock import MockSmsProvider


def _fake_response(json_body: dict, status_code: int = 200) -> httpx.Response:
    return httpx.Response(status_code, json=json_body, request=httpx.Request("GET", "https://api.kavenegar.com/x"))


def test_get_sms_provider_defaults_to_mock_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sms_provider_module.settings, "SMS_PROVIDER", "")
    assert isinstance(sms_provider_module.get_sms_provider(), MockSmsProvider)


def test_get_sms_provider_falls_back_to_mock_for_unknown_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sms_provider_module.settings, "SMS_PROVIDER", "some_other_gateway")
    assert isinstance(sms_provider_module.get_sms_provider(), MockSmsProvider)


def test_get_sms_provider_returns_kavenegar_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sms_provider_module.settings, "SMS_PROVIDER", "kavenegar")
    assert isinstance(sms_provider_module.get_sms_provider(), KavenegarSmsProvider)

    # Case-insensitive, matches the ".strip().lower()" in the factory.
    monkeypatch.setattr(sms_provider_module.settings, "SMS_PROVIDER", "Kavenegar")
    assert isinstance(sms_provider_module.get_sms_provider(), KavenegarSmsProvider)


def test_validate_kavenegar_config_passes_when_both_vars_set(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.integrations.sms_provider import kavenegar as kavenegar_module

    monkeypatch.setattr(kavenegar_module.settings, "SMS_API_KEY", "fake-key")
    monkeypatch.setattr(kavenegar_module.settings, "SMS_SENDER_LINE", "10008000")

    validate_kavenegar_config()  # should not raise


def test_validate_kavenegar_config_names_the_missing_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.integrations.sms_provider import kavenegar as kavenegar_module

    monkeypatch.setattr(kavenegar_module.settings, "SMS_API_KEY", "fake-key")
    monkeypatch.setattr(kavenegar_module.settings, "SMS_SENDER_LINE", "")
    with pytest.raises(SmsConfigError, match="SMS_SENDER_LINE"):
        validate_kavenegar_config()

    monkeypatch.setattr(kavenegar_module.settings, "SMS_API_KEY", "")
    monkeypatch.setattr(kavenegar_module.settings, "SMS_SENDER_LINE", "")
    with pytest.raises(SmsConfigError, match="SMS_API_KEY.*SMS_SENDER_LINE"):
        validate_kavenegar_config()


def test_validate_sms_provider_config_is_noop_for_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sms_provider_module.settings, "SMS_PROVIDER", "")
    sms_provider_module.validate_sms_provider_config()  # should not raise, nothing configured

    monkeypatch.setattr(sms_provider_module.settings, "SMS_PROVIDER", "mock")
    sms_provider_module.validate_sms_provider_config()  # should not raise


def test_validate_sms_provider_config_validates_kavenegar_when_selected(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.integrations.sms_provider import kavenegar as kavenegar_module

    monkeypatch.setattr(sms_provider_module.settings, "SMS_PROVIDER", "kavenegar")
    monkeypatch.setattr(kavenegar_module.settings, "SMS_API_KEY", "")
    monkeypatch.setattr(kavenegar_module.settings, "SMS_SENDER_LINE", "")

    with pytest.raises(SmsConfigError):
        sms_provider_module.validate_sms_provider_config()


def test_kavenegar_send_sms_raises_when_api_key_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.integrations.sms_provider import kavenegar as kavenegar_module

    monkeypatch.setattr(kavenegar_module.settings, "SMS_API_KEY", "")
    monkeypatch.setattr(kavenegar_module.settings, "SMS_SENDER_LINE", "10008000")
    with pytest.raises(SmsConfigError, match="SMS_API_KEY"):
        KavenegarSmsProvider().send_sms("+989120000000", "hello")


def test_kavenegar_send_sms_raises_when_sender_line_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.integrations.sms_provider import kavenegar as kavenegar_module

    monkeypatch.setattr(kavenegar_module.settings, "SMS_API_KEY", "fake-key")
    monkeypatch.setattr(kavenegar_module.settings, "SMS_SENDER_LINE", "")
    with pytest.raises(SmsConfigError, match="SMS_SENDER_LINE"):
        KavenegarSmsProvider().send_sms("+989120000000", "hello")


def test_kavenegar_send_sms_success_includes_sender_param(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.integrations.sms_provider import kavenegar as kavenegar_module

    monkeypatch.setattr(kavenegar_module.settings, "SMS_API_KEY", "fake-key")
    monkeypatch.setattr(kavenegar_module.settings, "SMS_SENDER_LINE", "10008000")

    def fake_get(url: str, params: dict, timeout: float) -> httpx.Response:
        assert "fake-key" in url
        assert params == {"receptor": "+989120000000", "message": "hello", "sender": "10008000"}
        return _fake_response({"return": {"status": 200, "message": "OK"}, "entries": [{"messageid": 123}]})

    monkeypatch.setattr(kavenegar_module.httpx, "get", fake_get)

    # Should not raise.
    KavenegarSmsProvider().send_sms("+989120000000", "hello")


def test_kavenegar_send_sms_raises_friendly_error_on_kavenegar_error_status(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.integrations.sms_provider import kavenegar as kavenegar_module

    monkeypatch.setattr(kavenegar_module.settings, "SMS_API_KEY", "fake-key")
    monkeypatch.setattr(kavenegar_module.settings, "SMS_SENDER_LINE", "10008000")

    def fake_get(url: str, params: dict, timeout: float) -> httpx.Response:
        # 418 = insufficient credit, per Kavenegar's documented error codes.
        return _fake_response({"return": {"status": 418, "message": "Insufficient credit"}})

    monkeypatch.setattr(kavenegar_module.httpx, "get", fake_get)

    with pytest.raises(SmsSendError):
        KavenegarSmsProvider().send_sms("+989120000000", "hello")


def test_kavenegar_send_sms_preserves_multiline_message_and_url_encodes_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    The branded OTP template (`sms_templates.build_otp_login_message`) is
    multi-line - this confirms `httpx` is handed the exact multi-line string
    (newlines intact, nothing collapsed/escaped) and that building the real
    request URL from it percent-encodes the newlines (`%0A`) rather than
    silently dropping them, exactly as a real Kavenegar send would.
    """
    from app.modules.integrations.sms_provider import kavenegar as kavenegar_module

    monkeypatch.setattr(kavenegar_module.settings, "SMS_API_KEY", "fake-key")
    monkeypatch.setattr(kavenegar_module.settings, "SMS_SENDER_LINE", "10008000")

    multiline_message = "انرژی پرداز\nکد ورود به سامانه: 12345\ncode: 12345\nEnergyPardaz.com"
    captured: dict = {}

    def fake_get(url: str, params: dict, timeout: float) -> httpx.Response:
        captured["params"] = params
        # Build the real request the same way httpx would, to prove the
        # newline survives encoding instead of being stripped beforehand.
        captured["request"] = httpx.Request("GET", url, params=params)
        return _fake_response({"return": {"status": 200, "message": "OK"}, "entries": [{"messageid": 1}]})

    monkeypatch.setattr(kavenegar_module.httpx, "get", fake_get)

    KavenegarSmsProvider().send_sms("+989120000000", multiline_message)

    assert captured["params"]["message"] == multiline_message
    assert "\n" in captured["params"]["message"]
    assert "%0A" in str(captured["request"].url)


def test_kavenegar_send_sms_raises_on_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.integrations.sms_provider import kavenegar as kavenegar_module

    monkeypatch.setattr(kavenegar_module.settings, "SMS_API_KEY", "fake-key")
    monkeypatch.setattr(kavenegar_module.settings, "SMS_SENDER_LINE", "10008000")

    def fake_get(url: str, params: dict, timeout: float) -> httpx.Response:
        raise httpx.ConnectTimeout("boom")

    monkeypatch.setattr(kavenegar_module.httpx, "get", fake_get)

    with pytest.raises(SmsSendError):
        KavenegarSmsProvider().send_sms("+989120000000", "hello")


def test_otp_request_returns_friendly_error_when_sms_provider_fails_for_new_phone_number(
    api, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    A brand-new phone number (no `users` row yet) sends SMS directly from
    auth/router.py, bypassing `send_notification()`'s broad try/except - so
    this path needs its own error handling to avoid a raw 500.
    """
    import app.modules.auth.router as auth_router_module
    from tests.conftest import random_phone

    class AlwaysFailsProvider:
        def send_sms(self, phone_number: str, message: str) -> None:
            raise SmsSendError("Kavenegar error 418: Insufficient credit")

    monkeypatch.setattr(auth_router_module, "get_sms_provider", lambda: AlwaysFailsProvider())

    r = api.post("/auth/otp/request", json={"phone_number": random_phone()})
    assert r.status_code == 502
    # The business-specific reason (e.g. "insufficient credit") must never
    # leak to the end user - only a single generic, friendly message.
    assert "insufficient credit" not in r.json()["detail"].lower()
    assert "credit" not in r.json()["detail"].lower()
