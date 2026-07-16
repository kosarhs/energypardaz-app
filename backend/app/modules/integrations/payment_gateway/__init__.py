"""
Payment gateway integration.

Phase 1 (now): only `MockPaymentGateway` exists - no real gateway account
has been set up yet, so `get_payment_gateway()` always returns the mock,
regardless of the `PAYMENT_GATEWAY` setting.

Later: once a real gateway (zarinpal, idpay, behpardakht, saman, ...) is
chosen, a real adapter class implementing the same `PaymentGateway`
interface will be added here, and this function will pick it based on
`settings.PAYMENT_GATEWAY`. No call sites elsewhere in the app will need
to change.
"""

from app.modules.integrations.payment_gateway.base import PaymentGateway
from app.modules.integrations.payment_gateway.mock import MockPaymentGateway


def get_payment_gateway() -> PaymentGateway:
    return MockPaymentGateway()
