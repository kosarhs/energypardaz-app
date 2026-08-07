"""
Real Kavenegar SMS integration (https://kavenegar.com/rest.html) - Phase 1's
chosen SMS provider now that a real (trial-credit) account exists.

Calls Kavenegar's plain "Send" REST endpoint directly via `httpx` (no extra
SDK dependency needed for one GET call):

    GET https://api.kavenegar.com/v1/{API-KEY}/sms/send.json
        ?receptor={phone}&message={text}&sender={line}

Implements the same `SmsProvider` interface as `MockSmsProvider`, so no
other module (auth, notifications, ...) needs to know or care which one is
active - see `__init__.py`'s `get_sms_provider()`.

`sender` is mandatory for this Kavenegar account - omitting it doesn't fall
back to some account default, it's rejected outright with Kavenegar's own
"412: sender line number is not valid" (this bit us once already: the very
first live test failed for exactly this reason). `validate_kavenegar_config()`
below exists so a missing `SMS_SENDER_LINE` (or `SMS_API_KEY`) is caught the
moment the backend/Celery process starts - see `main.py` / `celery_app.py` -
instead of only surfacing the first time a real user requests an OTP.
"""

import logging

import httpx

from app.core.config import settings
from app.modules.integrations.sms_provider.base import SmsProvider

logger = logging.getLogger("sms_provider")

_BASE_URL = "https://api.kavenegar.com/v1"
_TIMEOUT_SECONDS = 10.0

# Kavenegar's own `return.status` codes (distinct from the HTTP status -
# Kavenegar returns HTTP 200 even for most of its own error codes). Only
# used for server-side logging - the end user always sees one generic
# message (see auth/router.py), so a business detail like "insufficient
# credit" is never exposed to a random person requesting an OTP.
# Reference: https://kavenegar.com/rest.html#errors
_STATUS_MESSAGES: dict[int, str] = {
    401: "API key is missing or invalid.",
    402: "Account is not verified/activated yet.",
    403: "API access is forbidden for this account.",
    404: "API method not found.",
    405: "Wrong HTTP method used.",
    406: "Request is missing a mandatory field.",
    407: "Account does not have permission to use this sender line.",
    409: "Kavenegar server error - message was not sent.",
    411: "The phone number is not valid.",
    412: "The sender line number is not valid.",
    413: "The message text is empty.",
    414: "The message text is too long.",
    415: "Too many recipients in a single request.",
    416: "Kavenegar is rejecting requests from this server's IP address (whitelist it in the Kavenegar panel).",
    417: "Sending window (start/end date) is invalid.",
    418: "Account has insufficient credit.",
    422: "Kavenegar rejected the request data (invalid parameters).",
    424: "The message template was not found.",
    426: "This account's plan does not support this API method.",
    428: "This account is not allowed to send this message type.",
}


class SmsSendError(Exception):
    """Raised whenever a real SMS send fails for any reason (network, HTTP, or a Kavenegar-reported error). Callers decide how to surface this - see auth/router.py (turns it into one generic user-facing error) and notifications/service.py (already catches broad `Exception` and marks the notification 'failed')."""


class SmsConfigError(SmsSendError):
    """Raised when SMS_PROVIDER=kavenegar is selected but required configuration is missing/empty. A subclass of `SmsSendError` so it's caught by the same call sites without any extra handling - but it should normally never actually be raised there, since `validate_kavenegar_config()` is called eagerly at process startup (main.py / celery_app.py) and would have crashed the process already."""


# Every env var Kavenegar sending cannot function without. Keep this in
# sync with `Settings` in `app/core/config.py`.
_REQUIRED_ENV_VARS: tuple[str, ...] = ("SMS_API_KEY", "SMS_SENDER_LINE")


def validate_kavenegar_config() -> None:
    """
    Raises `SmsConfigError` naming every missing/empty required env var.
    Called eagerly at process startup (see `main.py` and `celery_app.py`) so
    a misconfiguration - e.g. forgetting `SMS_SENDER_LINE`, the actual cause
    of Kavenegar's "412: sender line number is not valid" - stops the
    backend/Celery container from starting at all, with a clear message
    naming exactly which variable is missing, instead of only being
    discovered the first time a real user requests an OTP.
    """
    missing = [name for name in _REQUIRED_ENV_VARS if not (getattr(settings, name, "") or "").strip()]
    if missing:
        raise SmsConfigError(
            "SMS_PROVIDER=kavenegar is set, but the following required environment "
            f"variable(s) are missing or empty: {', '.join(missing)}. Set them in .env "
            "and restart the backend/Celery containers."
        )


class KavenegarSmsProvider(SmsProvider):
    def send_sms(self, phone_number: str, message: str) -> None:
        # Defense-in-depth: the startup check should already have stopped
        # the process from ever getting here misconfigured, but this keeps
        # `send_sms` safe to call even if that check was somehow bypassed.
        validate_kavenegar_config()
        api_key = settings.SMS_API_KEY.strip()
        sender_line = settings.SMS_SENDER_LINE.strip()

        url = f"{_BASE_URL}/{api_key}/sms/send.json"
        params = {"receptor": phone_number, "message": message, "sender": sender_line}

        try:
            response = httpx.get(url, params=params, timeout=_TIMEOUT_SECONDS)
        except httpx.HTTPError as exc:
            logger.error("Network error calling Kavenegar for %s: %s", phone_number, exc)
            raise SmsSendError("Could not reach Kavenegar.") from exc

        try:
            body = response.json()
        except ValueError as exc:
            logger.error(
                "Kavenegar returned a non-JSON response (HTTP %s) for %s", response.status_code, phone_number
            )
            raise SmsSendError("Kavenegar returned an unexpected response.") from exc

        result = body.get("return") or {}
        kavenegar_status = result.get("status")

        if kavenegar_status != 200:
            reason = _STATUS_MESSAGES.get(kavenegar_status, result.get("message", "Unknown error"))
            logger.error(
                "Kavenegar send failed for %s: status=%s reason=%s", phone_number, kavenegar_status, reason
            )
            raise SmsSendError(f"Kavenegar error {kavenegar_status}: {reason}")

        message_id = _first_message_id(body)
        logger.info("Sent SMS via Kavenegar to %s (message id: %s)", phone_number, message_id)


def _first_message_id(body: dict) -> str | int | None:
    entries = body.get("entries") or []
    return entries[0].get("messageid") if entries else None
