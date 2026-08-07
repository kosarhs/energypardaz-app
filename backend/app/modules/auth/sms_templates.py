"""
SMS message templates for the auth module.

Kept as named functions in one place (instead of inline f-strings scattered
across `router.py`) so the wording can be found and changed in exactly one
spot - see the owner's explicit request that this not be repeated text.
"""

# قالب پیامک کد ورود، فرمت رسمی و برندشده‌ی شرکت است؛ متن و شکستن خط‌ها را
# بدون تایید صاحب پروژه تغییر ندهید.
def build_otp_login_message(code: str) -> str:
    return f"انرژی پرداز\nکد ورود به سامانه: {code}\ncode: {code}\nEnergyPardaz.com"
