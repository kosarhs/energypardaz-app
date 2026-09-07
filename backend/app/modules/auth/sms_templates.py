"""SMS message templates for the auth module."""

def build_otp_login_message(code: str) -> str:
    return f"\u0627\u0646\u0631\u0698\u06cc \u067e\u0631\u062f\u0627\u0632\n\u06a9\u062f \u0648\u0631\u0648\u062f \u0628\u0647 \u0633\u0627\u0645\u0627\u0646\u0647: {code}\ncode: {code}\nEnergyPardaz.com"