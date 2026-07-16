"""
SMS provider adapter interface.

Any real SMS provider (kavenegar, ghasedak, melipayamak, ...) implements
this same shape, so the rest of the app never needs to know which one is
active - it just calls `.send_sms(...)`. This is the same "interface +
swappable implementation" pattern the spec uses for the Phase 2 services
(see §9), applied here to Phase 1's single SMS provider.
"""

from typing import Protocol


class SmsProvider(Protocol):
    def send_sms(self, phone_number: str, message: str) -> None: ...
