"""
SMS provider integration.

`get_sms_provider()` picks the active implementation from the
`SMS_PROVIDER` env var (.env): `"kavenegar"` for the real Kavenegar REST
API (see `kavenegar.py`), anything else (empty, `"mock"`, or unrecognized)
falls back to `MockSmsProvider` so local development never needs a real
API key or spends real SMS credit. No call site elsewhere in the app
(auth, notifications, ...) needs to know or care which one is active - they
only ever call `.send_sms(phone_number, message)`.
"""

import logging

from app.core.config import settings
from app.modules.integrations.sms_provider.base import SmsProvider
from app.modules.integrations.sms_provider.kavenegar import KavenegarSmsProvider, validate_kavenegar_config
from app.modules.integrations.sms_provider.mock import MockSmsProvider

logger = logging.getLogger("sms_provider")


def get_sms_provider() -> SmsProvider:
    provider_name = (settings.SMS_PROVIDER or "").strip().lower()
    if provider_name == "kavenegar":
        return KavenegarSmsProvider()
    if provider_name and provider_name != "mock":
        logger.warning("Unknown SMS_PROVIDER=%r - falling back to the mock SMS sender.", provider_name)
    return MockSmsProvider()


def validate_sms_provider_config() -> None:
    """
    Eagerly validates the *selected* SMS provider's configuration - call
    this once at process startup (see `main.py` for the API process and
    `celery_app.py` for the worker/beat processes) so a misconfiguration
    (e.g. a missing `SMS_SENDER_LINE`) crashes the process immediately with
    a clear message, instead of only surfacing when a real user requests
    an OTP. A no-op for mock mode - nothing to configure there.
    """
    provider_name = (settings.SMS_PROVIDER or "").strip().lower()
    if provider_name == "kavenegar":
        validate_kavenegar_config()
