"""
Fake SMS sender for local development.

Instead of calling a real SMS gateway (and costing money / needing an API
key we don't have yet), this just logs the message so it can be read
straight from the terminal (or `docker compose logs backend`). Swap this
for a real provider adapter here in `integrations/sms_provider/` once a
real SMS account is ready - no other code needs to change, since
everything else only talks to the `SmsProvider` interface.
"""

import logging

from app.modules.integrations.sms_provider.base import SmsProvider

logger = logging.getLogger("sms_provider")


class MockSmsProvider(SmsProvider):
    def send_sms(self, phone_number: str, message: str) -> None:
        logger.info("[MOCK SMS] to %s: %s", phone_number, message)
