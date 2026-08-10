"""
Endpoint tests for the `auth` module - spec §7 ("Auth"). These make real
HTTP calls through TestClient against the real app/DB/Redis, exactly like
a Swagger UI session would, so a pass here means the actual running
endpoints behave correctly, not just that the code "looks right".
"""

from fastapi.testclient import TestClient

from tests.conftest import CapturingSmsProvider, create_user_and_login, random_phone


def test_otp_login_happy_path_creates_user_and_returns_tokens(api: TestClient, sms: CapturingSmsProvider) -> None:
    phone = random_phone()

    r = api.post("/auth/otp/request", json={"phone_number": phone})
    assert r.status_code == 200
    assert r.json() == {"message": "A verification code has been sent to your phone number."}

    code = sms.last_code()
    assert len(code) == 5 and code.isdigit()

    v = api.post("/auth/otp/verify", json={"phone_number": phone, "code": code})
    assert v.status_code == 200
    body = v.json()
    assert "access_token" in body and "refresh_token" in body
    assert body["token_type"] == "bearer"

    # The new access token must actually work against a real protected endpoint.
    me = api.get("/users/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["phone_number"] == phone
    assert me.json()["has_password"] is False


def test_otp_verify_with_wrong_code_is_rejected(api: TestClient, sms: CapturingSmsProvider) -> None:
    phone = random_phone()
    api.post("/auth/otp/request", json={"phone_number": phone})
    real_code = sms.last_code()
    wrong_code = "00000" if real_code != "00000" else "11111"

    r = api.post("/auth/otp/verify", json={"phone_number": phone, "code": wrong_code})
    assert r.status_code == 400
    assert "Invalid or expired" in r.json()["detail"]


def test_otp_code_is_single_use(api: TestClient, sms: CapturingSmsProvider) -> None:
    """A code that was already used successfully must not work a second time."""
    phone = random_phone()
    api.post("/auth/otp/request", json={"phone_number": phone})
    code = sms.last_code()

    first = api.post("/auth/otp/verify", json={"phone_number": phone, "code": code})
    assert first.status_code == 200

    second = api.post("/auth/otp/verify", json={"phone_number": phone, "code": code})
    assert second.status_code == 400


def test_otp_request_is_rate_limited_after_three_per_phone(api: TestClient, sms: CapturingSmsProvider) -> None:
    """Spec §8: OTP requests are rate-limited per phone number - exactly 3 allowed per window here."""
    phone = random_phone()

    for _ in range(3):
        r = api.post("/auth/otp/request", json={"phone_number": phone})
        assert r.status_code == 200

    fourth = api.post("/auth/otp/request", json={"phone_number": phone})
    assert fourth.status_code == 429


def test_otp_verify_is_rate_limited_after_seven_wrong_attempts_per_phone(
    api: TestClient, sms: CapturingSmsProvider
) -> None:
    """
    SECURITY: found during a review that /otp/verify had NO rate limit at
    all, letting a 5-digit code (100,000 possibilities) be brute-forced
    within its 5-minute lifetime. Confirms wrong attempts against a real
    (unguessed) code now get cut off well before that.
    """
    phone = random_phone()
    api.post("/auth/otp/request", json={"phone_number": phone})
    real_code = sms.last_code()
    wrong_code = "00000" if real_code != "00000" else "11111"

    for _ in range(7):
        r = api.post("/auth/otp/verify", json={"phone_number": phone, "code": wrong_code})
        assert r.status_code == 400

    eighth = api.post("/auth/otp/verify", json={"phone_number": phone, "code": wrong_code})
    assert eighth.status_code == 429

    # Even the CORRECT code is refused now - the attempt budget for this
    # phone number is spent, not just "wrong guesses stop counting".
    correct_attempt = api.post("/auth/otp/verify", json={"phone_number": phone, "code": real_code})
    assert correct_attempt.status_code == 429


def test_password_reset_verify_is_rate_limited_after_seven_wrong_attempts_per_phone(
    api: TestClient, sms: CapturingSmsProvider
) -> None:
    """Same brute-force protection as OTP login verify, for the password-reset code."""
    user = create_user_and_login(api, sms)
    forgot = api.post("/auth/password/forgot", json={"phone_number": user["phone"]})
    assert forgot.status_code == 200
    real_code = sms.last_code()
    wrong_code = "00000" if real_code != "00000" else "11111"

    for _ in range(7):
        r = api.post(
            "/auth/password/reset",
            json={"phone_number": user["phone"], "code": wrong_code, "new_password": "irrelevant-pass-1"},
        )
        assert r.status_code == 400

    eighth = api.post(
        "/auth/password/reset",
        json={"phone_number": user["phone"], "code": wrong_code, "new_password": "irrelevant-pass-1"},
    )
    assert eighth.status_code == 429


def test_refresh_rotates_token_and_old_refresh_token_cannot_be_reused(
    api: TestClient, sms: CapturingSmsProvider
) -> None:
    user = create_user_and_login(api, sms)
    old_refresh = user["refresh_token"]

    r = api.post("/auth/refresh", json={"refresh_token": old_refresh})
    assert r.status_code == 200
    new_tokens = r.json()
    assert new_tokens["refresh_token"] != old_refresh

    replay = api.post("/auth/refresh", json={"refresh_token": old_refresh})
    assert replay.status_code == 401
    assert "revoked" in replay.json()["detail"]


def test_logout_revokes_refresh_token(api: TestClient, sms: CapturingSmsProvider) -> None:
    user = create_user_and_login(api, sms)

    out = api.post("/auth/logout", json={"refresh_token": user["refresh_token"]})
    assert out.status_code == 200

    reuse = api.post("/auth/refresh", json={"refresh_token": user["refresh_token"]})
    assert reuse.status_code == 401


def test_login_with_username_password_happy_path_and_wrong_password(
    api: TestClient, sms: CapturingSmsProvider
) -> None:
    user = create_user_and_login(api, sms)
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    # Set a username + password while logged in (users module), then log in
    # via POST /auth/login instead of OTP.
    patch = api.patch("/users/me", json={"username": f"tester_{user['phone'][-6:]}"}, headers=headers)
    assert patch.status_code == 200
    set_pw = api.post("/users/me/password", json={"new_password": "correct-horse-123"}, headers=headers)
    assert set_pw.status_code == 200

    username = patch.json()["username"]

    good = api.post("/auth/login", json={"username": username, "password": "correct-horse-123"})
    assert good.status_code == 200
    assert "access_token" in good.json()

    bad = api.post("/auth/login", json={"username": username, "password": "totally-wrong-password"})
    assert bad.status_code == 401


def test_password_forgot_and_reset_flow(api: TestClient, sms: CapturingSmsProvider) -> None:
    user = create_user_and_login(api, sms)
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    username = f"resetme_{user['phone'][-6:]}"
    api.patch("/users/me", json={"username": username}, headers=headers)
    api.post("/users/me/password", json={"new_password": "original-password-1"}, headers=headers)

    forgot = api.post("/auth/password/forgot", json={"phone_number": user["phone"]})
    assert forgot.status_code == 200
    reset_code = sms.last_code()

    reset = api.post(
        "/auth/password/reset",
        json={"phone_number": user["phone"], "code": reset_code, "new_password": "brand-new-password-2"},
    )
    assert reset.status_code == 200

    old_login = api.post("/auth/login", json={"username": username, "password": "original-password-1"})
    assert old_login.status_code == 401

    new_login = api.post("/auth/login", json={"username": username, "password": "brand-new-password-2"})
    assert new_login.status_code == 200
