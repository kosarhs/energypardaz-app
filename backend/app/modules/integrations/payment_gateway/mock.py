"""
Fake payment gateway for local development and the automated test suite.

Returns a fake, non-resolvable URL + fake reference instead of talking to
any real gateway, so the mock-only dev endpoints
(`POST /wallet/transactions/{id}/mock-callback`,
`POST /purchase/orders/{id}/mock-confirm-payment` - see those routers) can
resolve a payment attempt by hand, without ever making a network call.
`verify_payment` always reports success, since nothing meaningful can be
verified for a fake payment - real verification only happens with
`ZarinpalPaymentGateway` (see zarinpal.py).
"""

import logging
import secrets
from decimal import Decimal
from uuid import UUID

from app.modules.integrations.payment_gateway.base import PaymentGateway

logger = logging.getLogger("payment_gateway")


class MockPaymentGateway(PaymentGateway):
    name = "mock"

    def create_payment_redirect(
        self,
        reference_id: UUID,
        amount_toman: Decimal,
        *,
        callback_path: str,
        description: str = "",
    ) -> tuple[str, str]:
        gateway_ref = f"MOCK-{secrets.token_hex(6).upper()}"
        logger.info(
            "[MOCK PAYMENT GATEWAY] redirect requested for %s, amount %s Toman, ref %s (callback_path=%s)",
            reference_id,
            amount_toman,
            gateway_ref,
            callback_path,
        )
        return f"http://localhost:3000/payment/mock?orderId={reference_id}&ref={gateway_ref}", gateway_ref
    def get_payment_redirect_url(self, gateway_ref: str) -> str:
        """
        Builds the redirect URL for an existing mock payment attempt.

        This keeps the same gateway reference and does not create a new
        payment attempt.
        """
        if not gateway_ref.strip():
            raise ValueError("Payment gateway reference is empty.")

        return f"http://localhost:3000/payment/mock/{gateway_ref}"
    def verify_payment(self, gateway_ref: str, amount_toman: Decimal) -> tuple[bool, str]:
        logger.info("[MOCK PAYMENT GATEWAY] verify requested for ref %s, amount %s - always succeeds", gateway_ref, amount_toman)
        return True, "MOCK-VERIFIED"
