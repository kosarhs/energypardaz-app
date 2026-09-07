"""
Payment gateway adapter interface.

Whichever real payment gateway is active (zarinpal now, idpay/behpardakht/
saman possibly later - see spec §12 / §13), it implements this same shape,
so the rest of the app never needs to know which one is active - it just
calls `.create_payment_redirect(...)` then, once the user's browser comes
back, `.verify_payment(...)`. Same "interface + swappable implementation"
pattern already used for `sms_provider`.
"""

from decimal import Decimal
from typing import Protocol
from uuid import UUID


class PaymentGateway(Protocol):
    # Short, stable identifier stored in `payment_transactions.gateway`
    # (spec §6) - e.g. "mock", "zarinpal".
    name: str

    def create_payment_redirect(
        self,
        reference_id: UUID,
        amount_toman: Decimal,
        *,
        callback_path: str,
        description: str = "",
    ) -> tuple[str, str]:
        """
        Starts a new payment attempt for `reference_id` (an order or wallet
        transaction UUID - this module doesn't care which). `callback_path`
        is a path on OUR OWN frontend (e.g. "/payment/callback?kind=order&
        ref=<id>") that the gateway must redirect the user's browser back to
        once payment finishes - the caller is responsible for encoding
        enough information in it (which kind of payment, which record) to
        resolve it on return, since the gateway itself only ever gives back
        its own reference/status.

        Returns (redirect_url, gateway_ref) - the URL to send the user's
        browser to, and the gateway's own reference ID for this attempt
        (e.g. Zarinpal's "Authority") - store `gateway_ref` and compare it
        against what the gateway reports back at callback time, so a
        forged/reused reference can never resolve someone else's payment.
        """
        ...

    def get_payment_redirect_url(self, gateway_ref: str) -> str:
        """
        Builds the payment redirect URL for an existing payment attempt.

        This is used when the user wants to continue a payment that already
        has a gateway reference. It must NOT create a new payment attempt
        or generate a new gateway reference.
        """
        ...

    def verify_payment(self, gateway_ref: str, amount_toman: Decimal) -> tuple[bool, str]:
        """
        Confirms with the gateway, server-to-server, whether the payment
        attempt identified by `gateway_ref` actually succeeded. This - not
        any status flag the gateway appends to the browser redirect - is
        the one source of truth callers must act on before marking
        anything paid (see purchase/router.py's and wallet/router.py's
        payment callback routes).

        Returns (verified, message) - `message` is a human-readable success
        detail (e.g. the gateway's own transaction ref ID) on success, or a
        human-readable failure reason otherwise.
        """
        ...