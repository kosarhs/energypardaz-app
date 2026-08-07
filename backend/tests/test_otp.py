"""
Unit tests for OTP code generation (`app.modules.auth.otp`) and the branded
SMS message template (`app.modules.auth.sms_templates`). These don't touch
the network or an SMS provider - see `test_auth.py` for the end-to-end
`POST /auth/otp/request` -> `POST /auth/otp/verify` flow, and
`test_sms_provider.py` for Kavenegar-specific behavior.
"""

from app.modules.auth.otp import OTP_LENGTH, generate_and_store_otp, verify_otp
from app.modules.auth.sms_templates import build_otp_login_message
from tests.conftest import random_phone


def test_otp_length_constant_is_five() -> None:
    assert OTP_LENGTH == 5


def test_generated_otp_code_is_always_exactly_five_digits() -> None:
    # Generated many times since it's random - a flaky length would show up
    # as an occasional 4-digit code if a leading "0" were ever dropped.
    for _ in range(50):
        code = generate_and_store_otp("login", random_phone())
        assert len(code) == 5, f"Expected a 5-digit code, got {code!r} (length {len(code)})"
        assert code.isdigit()


def test_generated_otp_code_can_have_a_leading_zero_and_still_verify(monkeypatch) -> None:
    """
    Each digit is chosen independently (not formatted from a random int), so
    a leading zero is possible and must not be silently stripped anywhere -
    a naive `f"{secrets.randbelow(99999):05d}"`-less mistake would still
    work here, but this pins the actual verify path end-to-end.
    """
    from app.modules.auth import otp as otp_module

    monkeypatch.setattr(otp_module.secrets, "choice", lambda _population: "0")
    phone = random_phone()
    code = generate_and_store_otp("login", phone)

    assert code == "00000"
    assert verify_otp("login", phone, "00000") is True


def test_build_otp_login_message_matches_the_exact_branded_template() -> None:
    message = build_otp_login_message("12345")
    assert message == "انرژی پرداز\nکد ورود به سامانه: 12345\ncode: 12345\nEnergyPardaz.com"

    lines = message.split("\n")
    assert lines == [
        "انرژی پرداز",
        "کد ورود به سامانه: 12345",
        "code: 12345",
        "EnergyPardaz.com",
    ]
