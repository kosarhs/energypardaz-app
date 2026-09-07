"""
Real Zarinpal integration - REST API v4
(https://docs.zarinpal.com/paymentGateway/). Works identically in sandbox
and production; only the base domain differs, controlled entirely by
`settings.PAYMENT_GATEWAY_MODE` (never hardcoded).

Two network calls per payment attempt, matching `PaymentGateway`'s two
methods:

1. `create_payment_redirect` -> POST .../payment/request.json to get an
   `authority` (Zarinpal's own reference for this attempt), then builds the
   `.../StartPay/{authority}` URL the user's browser is sent to.
2. `verify_payment` -> POST .../payment/verify.json - not wired into any
   route yet (that's a later step); will be called from our own callback
   route(s) after Zarinpal redirects the user's browser back to our
   frontend. This call - not the `Status=OK`/`NOK` query param Zarinpal
   appends to that redirect - must be the only source of truth for whether
   money actually moved; a client-supplied "OK" must never be trusted on
   its own.

Every amount in this app is Toman (`amount_toman` everywhere, see e.g.
`purchase/models.py`'s docstring) - Zarinpal supports that directly via
`"currency": "IRT"` in the request/verify payloads, so no Rial conversion
is needed anywhere in this file.
"""

import logging
from decimal import Decimal
from uuid import UUID

import httpx

from app.core.config import settings
from app.modules.integrations.payment_gateway.base import PaymentGateway
from app.modules.integrations.payment_gateway.config import get_zarinpal_merchant_id, resolve_zarinpal_urls

logger = logging.getLogger("payment_gateway")

_TIMEOUT_SECONDS = 15.0

# Sandbox always "succeeds" with fake money; production charges a real
# card - which one is used is controlled purely by PAYMENT_GATEWAY_MODE,
# resolved via `config.resolve_zarinpal_urls()` (never hardcoded here).
_REQUIRED_ENV_VARS: tuple[str, ...] = ("PAYMENT_GATEWAY_MERCHANT_ID",)


class PaymentConfigError(RuntimeError):
    """Raised when PAYMENT_GATEWAY=zarinpal is selected but required configuration is missing/invalid - see validate_zarinpal_config(), called eagerly at process startup (main.py / celery_app.py), the same fail-fast pattern used for Kavenegar SMS (see sms_provider/kavenegar.py)."""


class PaymentGatewayError(Exception):
    """Raised when a Zarinpal payment-request call fails outright (network error, malformed response, or a Zarinpal-reported error code) - callers turn this into a friendly 502 for the user rather than a raw 500."""


def validate_zarinpal_config() -> None:
    missing = [name for name in _REQUIRED_ENV_VARS if not (getattr(settings, name, "") or "").strip()]
    if missing:
        raise PaymentConfigError(
            "PAYMENT_GATEWAY=zarinpal is set, but the following required environment "
            f"variable(s) are missing or empty: {', '.join(missing)}. Set them in .env "
            "and restart the backend/Celery containers."
        )
    try:
        resolve_zarinpal_urls()
    except ValueError as exc:
        raise PaymentConfigError(str(exc)) from exc


class ZarinpalPaymentGateway(PaymentGateway):
    name = "zarinpal"

    def create_payment_redirect(
        self,
        reference_id: UUID,
        amount_toman: Decimal,
        *,
        callback_path: str,
        description: str = "",
    ) -> tuple[str, str]:
        validate_zarinpal_config()
        urls = resolve_zarinpal_urls()
        callback_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}{callback_path}"

        payload = {
            "merchant_id": get_zarinpal_merchant_id(),
            "amount": int(amount_toman),
            "currency": "IRT",
            "description": description or f"Electricity Platform payment {reference_id}",
            "callback_url": callback_url,
        }
        try:
            response = httpx.post(urls.request_url, json=payload, timeout=_TIMEOUT_SECONDS)
        except httpx.HTTPError as exc:
            logger.error("[ZARINPAL] network error on payment request for %s: %s", reference_id, exc)
            raise PaymentGatewayError("Could not reach the Zarinpal payment gateway.") from exc

        body = _parse_json(response)
        if body is None:
            logger.error(
                "[ZARINPAL] non-JSON response (HTTP %s) on payment request for %s",
                response.status_code,
                reference_id,
            )
            raise PaymentGatewayError("The payment gateway returned an unexpected response.")

        data = body.get("data") or {}
        code = data.get("code")
        if code != 100:
            reason = _error_reason(body.get("errors")) or data.get("message") or "Unknown error"
            logger.error("[ZARINPAL] payment request failed for %s: code=%s reason=%s", reference_id, code, reason)
            raise PaymentGatewayError(f"Zarinpal rejected the payment request (code {code}): {reason}")

        authority = data["authority"]
        redirect_url = f"{urls.startpay_base_url}/{authority}"
        logger.info("[ZARINPAL] payment request created for %s: authority=%s", reference_id, authority)
        return redirect_url, authority
    def get_payment_redirect_url(self, gateway_ref: str) -> str:
        """
        Builds the redirect URL for an existing Zarinpal payment attempt.

        This does not create a new payment request. It only reconstructs
        the StartPay URL from the existing Authority so the user can
        continue the same payment attempt.
        """
        validate_zarinpal_config()
        urls = resolve_zarinpal_urls()

        if not gateway_ref.strip():
            raise PaymentGatewayError("Payment gateway reference is empty.")

        return f"{urls.startpay_base_url}/{gateway_ref}"
    def verify_payment(self, gateway_ref: str, amount_toman: Decimal) -> tuple[bool, str]:
        validate_zarinpal_config()
        urls = resolve_zarinpal_urls()
        payload = {
            "merchant_id": get_zarinpal_merchant_id(),
            "amount": int(amount_toman),
            "currency": "IRT",
            "authority": gateway_ref,
        }
        try:
            response = httpx.post(urls.verify_url, json=payload, timeout=_TIMEOUT_SECONDS)
        except httpx.HTTPError as exc:
            logger.error("[ZARINPAL] network error verifying authority %s: %s", gateway_ref, exc)
            return False, "Could not reach the Zarinpal payment gateway to verify this payment."

        body = _parse_json(response) or {}
        data = body.get("data") or {}
        code = data.get("code")

        # 100 = verified just now, 101 = already verified earlier (e.g. the
        # user refreshed the callback page) - both mean the payment is
        # genuinely successful, neither is a failure.
        if code in (100, 101):
            ref_id = data.get("ref_id")
            logger.info("[ZARINPAL] payment verified for authority %s: ref_id=%s", gateway_ref, ref_id)
            return True, f"Verified (ref_id={ref_id})"

        reason = _error_reason(body.get("errors")) or data.get("message") or "Payment could not be verified"
        logger.warning("[ZARINPAL] verify failed for authority %s: code=%s reason=%s", gateway_ref, code, reason)
        return False, reason


def _parse_json(response: httpx.Response) -> dict | None:
    try:
        return response.json()
    except ValueError:
        return None


def _error_reason(errors: object) -> str | None:
    """Zarinpal's `errors` field is `[]` on success, or an object/list describing what went wrong on failure - shape isn't perfectly consistent across error types, so this handles both."""
    if isinstance(errors, dict):
        message = errors.get("message")
        return str(message) if message else None
    if isinstance(errors, list) and errors:
        first = errors[0]
        if isinstance(first, dict):
            return str(first.get("message") or first)
        return str(first)
    return None
