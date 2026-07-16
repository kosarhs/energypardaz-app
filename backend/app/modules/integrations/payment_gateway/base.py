"""
Payment gateway adapter interface.

Whichever real payment gateway is eventually chosen (zarinpal, idpay,
behpardakht, saman, ... - see spec §12 / §13), it will implement this same
shape, so the rest of the app never needs to know which one is active - it
just calls `.create_payment_redirect(...)`. Same "interface + swappable
implementation" pattern already used for `sms_provider`.
"""

from decimal import Decimal
from typing import Protocol
from uuid import UUID


class PaymentGateway(Protocol):
    #  Short, stable identifier stored in `payment_transactions.gateway`
    # (spec §6) - e.g. "mock" now, "zarinpal" later.
    name: str

    def create_payment_redirect(self, order_id: UUID, amount_toman: Decimal) -> tuple[str, str]:
        """Returns (redirect_url, gateway_ref) - the URL to send the user to, and the gateway's own reference ID for this payment attempt."""
        ...
