"""
Zarinpal base-URL resolution - config only, no HTTP calls happen here.

Zarinpal exposes the exact same REST API shape on two different domains,
selected purely by `PAYMENT_GATEWAY_MODE` (never hardcoded anywhere else):
- sandbox: https://sandbox.zarinpal.com - fake payments, no real merchant
  account needed (Zarinpal's sandbox does not validate
  PAYMENT_GATEWAY_MERCHANT_ID against a real account).
- production: https://api.zarinpal.com - real money, requires a real
  merchant ID issued by Zarinpal.

`resolve_zarinpal_urls()` is the only place this branching happens - the
actual request/verify calls (see zarinpal.py) always go through it instead
of hardcoding a mode check themselves.
"""

from dataclasses import dataclass

from app.core.config import settings

_REQUEST_PATH = "/pg/v4/payment/request.json"
_VERIFY_PATH = "/pg/v4/payment/verify.json"

_BASE_URLS = {
    "sandbox": "https://sandbox.zarinpal.com",
    "production": "https://api.zarinpal.com",
}

# Zarinpal's payment *start* page (StartPay - where the user's browser
# actually lands to enter card details) has always lived on a different
# subdomain than the REST API itself, even in production - not a typo.
_STARTPAY_BASE_URLS = {
    "sandbox": "https://sandbox.zarinpal.com/pg/StartPay",
    "production": "https://payment.zarinpal.com/pg/StartPay",
}


@dataclass(frozen=True)
class ZarinpalUrls:
    request_url: str
    verify_url: str
    startpay_base_url: str


def get_zarinpal_mode() -> str:
    return (settings.PAYMENT_GATEWAY_MODE or "sandbox").strip().lower()


def get_zarinpal_merchant_id() -> str:
    return (settings.PAYMENT_GATEWAY_MERCHANT_ID or "").strip()


def resolve_zarinpal_urls(mode: str | None = None) -> ZarinpalUrls:
    """
    Resolves the request/verify/StartPay URLs for `mode` (defaults to the
    configured `PAYMENT_GATEWAY_MODE`). Raises `ValueError` for anything
    other than "sandbox"/"production" so a typo'd env var is caught
    immediately instead of silently building a URL for the wrong domain.
    """
    resolved_mode = (mode if mode is not None else get_zarinpal_mode()).strip().lower()
    if resolved_mode not in _BASE_URLS:
        raise ValueError(f"PAYMENT_GATEWAY_MODE must be 'sandbox' or 'production', got {resolved_mode!r}.")
    base = _BASE_URLS[resolved_mode]
    return ZarinpalUrls(
        request_url=f"{base}{_REQUEST_PATH}",
        verify_url=f"{base}{_VERIFY_PATH}",
        startpay_base_url=_STARTPAY_BASE_URLS[resolved_mode],
    )
