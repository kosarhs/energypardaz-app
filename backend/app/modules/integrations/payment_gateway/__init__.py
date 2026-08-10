"""
Payment gateway integration.

`get_payment_gateway()` picks the adapter based on `settings.PAYMENT_GATEWAY`
- "zarinpal" for the real Zarinpal integration (sandbox or production,
controlled by `PAYMENT_GATEWAY_MODE`), anything else (including empty/unset,
for local dev and the automated test suite) falls back to
`MockPaymentGateway`. No call site elsewhere in the app needs to know or
care which one is active - same pattern as `sms_provider`.
"""

import logging

from app.core.config import settings
from app.modules.integrations.payment_gateway.base import PaymentGateway
from app.modules.integrations.payment_gateway.mock import MockPaymentGateway
from app.modules.integrations.payment_gateway.zarinpal import ZarinpalPaymentGateway, validate_zarinpal_config

logger = logging.getLogger("payment_gateway")


def get_payment_gateway() -> PaymentGateway:
    provider_name = (settings.PAYMENT_GATEWAY or "").strip().lower()
    if provider_name == "zarinpal":
        return ZarinpalPaymentGateway()
    if provider_name and provider_name != "mock":
        logger.warning("Unknown PAYMENT_GATEWAY=%r - falling back to the mock payment gateway.", provider_name)
    return MockPaymentGateway()


def validate_payment_gateway_config() -> None:
    """
    Eagerly validates the *selected* payment gateway's configuration - call
    this once at process startup (see `main.py` for the API process and
    `celery_app.py` for the worker/beat processes) so a misconfiguration
    (e.g. a missing `PAYMENT_GATEWAY_MERCHANT_ID`) crashes the process
    immediately with a clear message, instead of only surfacing the first
    time a real user tries to pay. A no-op for mock mode - nothing to
    configure there.
    """
    provider_name = (settings.PAYMENT_GATEWAY or "").strip().lower()
    if provider_name == "zarinpal":
        validate_zarinpal_config()
