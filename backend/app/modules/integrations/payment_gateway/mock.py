"""
Fake payment gateway for local development.

No real payment gateway account has been chosen/paid for yet (see spec §13
checklist - "Final payment gateway ... chosen, API credentials obtained").
This just logs the request and returns a fake URL + fake reference instead
of real ones, so the rest of the flow (order/wallet status transitions, a
future webhook callback, `payment_transactions` audit rows, frontend
"redirect to gateway" step) can be built and tested against a predictable
mock now - exactly like `MockSmsProvider` for OTP codes. Swap this for a
real adapter here once a gateway is chosen - no other code needs to
change, since everything else only talks to the `PaymentGateway` interface.
"""

import logging
import secrets
from decimal import Decimal
from uuid import UUID

from app.modules.integrations.payment_gateway.base import PaymentGateway

logger = logging.getLogger("payment_gateway")


class MockPaymentGateway(PaymentGateway):
    name = "mock"

    def create_payment_redirect(self, order_id: UUID, amount_toman: Decimal) -> tuple[str, str]:
        gateway_ref = f"MOCK-{secrets.token_hex(6).upper()}"
        logger.info(
            "[MOCK PAYMENT GATEWAY] redirect requested for %s, amount %s Toman, ref %s",
            order_id,
            amount_toman,
            gateway_ref,
        )
        return f"https://fake-payment-gateway.local/pay/{order_id}", gateway_ref
