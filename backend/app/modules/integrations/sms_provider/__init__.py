"""
SMS provider integration.

Phase 1 (now): only `MockSmsProvider` exists - no real SMS account has been
set up yet, so `get_sms_provider()` always returns the mock, regardless of
the `SMS_PROVIDER` setting.

Later: once a real SMS provider (kavenegar, ghasedak, melipayamak, ...) is
chosen and an API key is available, a real adapter class implementing the
same `SmsProvider` interface will be added here, and this function will
pick it based on `settings.SMS_PROVIDER`. No call sites elsewhere in the
app will need to change.
"""

from app.modules.integrations.sms_provider.base import SmsProvider
from app.modules.integrations.sms_provider.mock import MockSmsProvider


def get_sms_provider() -> SmsProvider:
    return MockSmsProvider()
