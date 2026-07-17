"""
Endpoint tests for the `notifications` module - spec §7 ("Notifications").
Covers GET /notifications, PATCH /notifications/{id}/read, ownership, and
every automatic trigger point: OTP sent (auth), a payment succeeding
(wallet deposit, purchase order, wallet withdrawal approval), and a
ticket's status changing (both the regular and admin endpoints).
"""

from fastapi.testclient import TestClient

from tests.conftest import CapturingSmsProvider, create_user_and_login, random_phone


def _create_ticket(api: TestClient, headers: dict, **overrides) -> dict:
    payload = {"subject": "Notif test ticket", "category": "billing", "priority": "normal", "message": "help"}
    payload.update(overrides)
    r = api.post("/tickets", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _create_and_pay_order(api: TestClient, headers: dict, kwh: int = 2) -> str:
    created = api.post(
        "/purchase/orders",
        json={"off_peak_kwh": kwh, "mid_peak_kwh": 0, "peak_kwh": 0, "period_start": "2026-07-01", "period_end": "2026-07-31"},
        headers=headers,
    )
    assert created.status_code == 201
    order_id = created.json()["id"]
    api.post(f"/purchase/orders/{order_id}/pay", headers=headers)
    return order_id


# ---------------------------------------------------------------------------
# Basic list / read / ownership
# ---------------------------------------------------------------------------


def test_new_user_starts_with_no_notifications(api: TestClient, auth_headers: dict) -> None:
    r = api.get("/notifications", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == []


def test_mark_notification_read_sets_is_read_and_read_at(api: TestClient, auth_headers: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 10000}, headers=auth_headers)
    deposit_id = api.get("/wallet/transactions", headers=auth_headers).json()[0]["id"]
    api.post(f"/wallet/transactions/{deposit_id}/mock-callback", json={"status": "success"}, headers=auth_headers)

    notifications = api.get("/notifications", headers=auth_headers).json()
    assert len(notifications) == 1
    notif = notifications[0]
    assert notif["is_read"] is False
    assert notif["read_at"] is None

    marked = api.patch(f"/notifications/{notif['id']}/read", headers=auth_headers)
    assert marked.status_code == 200
    assert marked.json()["is_read"] is True
    assert marked.json()["read_at"] is not None

    # Marking an already-read notification again is a harmless no-op, not an error.
    again = api.patch(f"/notifications/{notif['id']}/read", headers=auth_headers)
    assert again.status_code == 200
    assert again.json()["is_read"] is True


def test_cannot_mark_another_users_notification_read(api: TestClient, auth_headers: dict, auth_headers_b: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 5000}, headers=auth_headers)
    deposit_id = api.get("/wallet/transactions", headers=auth_headers).json()[0]["id"]
    api.post(f"/wallet/transactions/{deposit_id}/mock-callback", json={"status": "success"}, headers=auth_headers)
    notif_id = api.get("/notifications", headers=auth_headers).json()[0]["id"]

    r = api.patch(f"/notifications/{notif_id}/read", headers=auth_headers_b)
    assert r.status_code == 404


def test_marking_unknown_notification_is_404(api: TestClient, auth_headers: dict) -> None:
    r = api.patch("/notifications/00000000-0000-0000-0000-000000000000/read", headers=auth_headers)
    assert r.status_code == 404


def test_is_read_filter(api: TestClient, auth_headers: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 1000}, headers=auth_headers)
    deposit_id = api.get("/wallet/transactions", headers=auth_headers).json()[0]["id"]
    api.post(f"/wallet/transactions/{deposit_id}/mock-callback", json={"status": "success"}, headers=auth_headers)
    notif_id = api.get("/notifications", headers=auth_headers).json()[0]["id"]
    api.patch(f"/notifications/{notif_id}/read", headers=auth_headers)

    unread = api.get("/notifications", params={"is_read": False}, headers=auth_headers).json()
    read = api.get("/notifications", params={"is_read": True}, headers=auth_headers).json()
    assert all(n["is_read"] is False for n in unread)
    assert all(n["is_read"] is True for n in read)
    assert any(n["id"] == notif_id for n in read)


# ---------------------------------------------------------------------------
# Trigger: OTP sent
# ---------------------------------------------------------------------------


def test_otp_login_for_existing_user_creates_notification(api: TestClient, auth_headers: dict, user_a: dict, sms: CapturingSmsProvider) -> None:
    before = len(sms.messages)
    r = api.post("/auth/otp/request", json={"phone_number": user_a["phone"]})
    assert r.status_code == 200
    assert len(sms.messages) == before + 1  # sent exactly once, not duplicated

    notifications = api.get("/notifications", headers=auth_headers).json()
    otp_notifs = [n for n in notifications if n["template_key"] == "otp_login"]
    assert len(otp_notifs) == 1
    assert otp_notifs[0]["channel"] == "sms"
    assert otp_notifs[0]["status"] == "sent"


def test_otp_request_for_brand_new_phone_number_sends_sms_but_no_notification_row(
    api: TestClient, sms: CapturingSmsProvider
) -> None:
    """A phone number with no account yet has nowhere to attach a notifications row - the SMS still goes out either way."""
    brand_new_phone = random_phone()
    before = len(sms.messages)

    r = api.post("/auth/otp/request", json={"phone_number": brand_new_phone})
    assert r.status_code == 200
    assert len(sms.messages) == before + 1
    assert sms.messages[-1][0] == brand_new_phone

    # Now actually create the account and confirm it genuinely has zero notifications.
    code = sms.last_code()
    verify = api.post("/auth/otp/verify", json={"phone_number": brand_new_phone, "code": code})
    headers = {"Authorization": f"Bearer {verify.json()['access_token']}"}
    assert api.get("/notifications", headers=headers).json() == []


def test_password_forgot_creates_notification(api: TestClient, auth_headers: dict, user_a: dict, sms: CapturingSmsProvider) -> None:
    username = f"pwreset_{user_a['phone'][-9:]}"
    api.patch("/users/me", json={"username": username}, headers=auth_headers)
    api.post("/users/me/password", json={"new_password": "original-pw-1"}, headers=auth_headers)

    forgot = api.post("/auth/password/forgot", json={"phone_number": user_a["phone"]})
    assert forgot.status_code == 200

    notifications = api.get("/notifications", headers=auth_headers).json()
    reset_notifs = [n for n in notifications if n["template_key"] == "otp_password_reset"]
    assert len(reset_notifs) == 1
    assert reset_notifs[0]["status"] == "sent"

    # And the flow is still genuinely usable end to end with the captured code.
    code = sms.last_code()
    reset = api.post(
        "/auth/password/reset", json={"phone_number": user_a["phone"], "code": code, "new_password": "brand-new-pw-2"}
    )
    assert reset.status_code == 200


# ---------------------------------------------------------------------------
# Trigger: a payment succeeds
# ---------------------------------------------------------------------------


def test_wallet_deposit_success_creates_notification(api: TestClient, auth_headers: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 25000}, headers=auth_headers)
    deposit_id = api.get("/wallet/transactions", headers=auth_headers).json()[0]["id"]

    api.post(f"/wallet/transactions/{deposit_id}/mock-callback", json={"status": "success"}, headers=auth_headers)

    notifications = api.get("/notifications", headers=auth_headers).json()
    matches = [n for n in notifications if n["template_key"] == "wallet_deposit_success"]
    assert len(matches) == 1
    assert matches[0]["payload"]["amount"] == "25000.00"


def test_wallet_deposit_failure_creates_no_notification(api: TestClient, auth_headers: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 3000}, headers=auth_headers)
    deposit_id = api.get("/wallet/transactions", headers=auth_headers).json()[0]["id"]

    api.post(f"/wallet/transactions/{deposit_id}/mock-callback", json={"status": "failed"}, headers=auth_headers)

    notifications = api.get("/notifications", headers=auth_headers).json()
    assert not any(n["template_key"] == "wallet_deposit_success" for n in notifications)


def test_order_payment_success_creates_notification(api: TestClient, auth_headers: dict) -> None:
    order_id = _create_and_pay_order(api, auth_headers, kwh=5)  # 5 * 300 = 1500 Toman

    api.post(f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "paid"}, headers=auth_headers)

    notifications = api.get("/notifications", headers=auth_headers).json()
    matches = [n for n in notifications if n["template_key"] == "order_payment_success"]
    assert len(matches) == 1
    assert matches[0]["payload"]["order_id"] == order_id
    assert matches[0]["payload"]["amount"] == "1500.00"


def test_order_payment_failure_creates_no_notification(api: TestClient, auth_headers: dict) -> None:
    order_id = _create_and_pay_order(api, auth_headers)

    api.post(f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "failed"}, headers=auth_headers)

    notifications = api.get("/notifications", headers=auth_headers).json()
    assert not any(n["template_key"] == "order_payment_success" for n in notifications)


def test_wallet_withdrawal_approval_creates_notification(api: TestClient, auth_headers: dict, super_admin_headers: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 50000}, headers=auth_headers)
    deposit_id = api.get("/wallet/transactions", headers=auth_headers).json()[0]["id"]
    api.post(f"/wallet/transactions/{deposit_id}/mock-callback", json={"status": "success"}, headers=auth_headers)

    withdraw = api.post("/wallet/withdraw", json={"amount": 20000}, headers=auth_headers)
    withdraw_id = withdraw.json()["transaction"]["id"]

    approve = api.post(f"/admin/wallet-withdrawals/{withdraw_id}/approve", headers=super_admin_headers)
    assert approve.status_code == 200

    notifications = api.get("/notifications", headers=auth_headers).json()
    matches = [n for n in notifications if n["template_key"] == "wallet_withdrawal_approved"]
    assert len(matches) == 1
    assert matches[0]["payload"]["amount"] == "20000.00"


# ---------------------------------------------------------------------------
# Trigger: a ticket's status changes
# ---------------------------------------------------------------------------


def test_ticket_status_change_via_status_endpoint_creates_notification(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    ticket = _create_ticket(api, auth_headers)

    r = api.patch(f"/tickets/{ticket['id']}/status", json={"status": "in_review"}, headers=super_admin_headers)
    assert r.status_code == 200

    notifications = api.get("/notifications", headers=auth_headers).json()
    matches = [n for n in notifications if n["template_key"] == "ticket_status_changed"]
    assert len(matches) == 1
    assert matches[0]["payload"] == {"ticket_id": ticket["id"], "old_status": "open", "new_status": "in_review"}


def test_setting_ticket_to_same_status_does_not_duplicate_notification(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    ticket = _create_ticket(api, auth_headers)
    api.patch(f"/tickets/{ticket['id']}/status", json={"status": "in_review"}, headers=super_admin_headers)

    # Same status again - should be a no-op, not a second notification.
    api.patch(f"/tickets/{ticket['id']}/status", json={"status": "in_review"}, headers=super_admin_headers)

    notifications = api.get("/notifications", headers=auth_headers).json()
    matches = [n for n in notifications if n["template_key"] == "ticket_status_changed"]
    assert len(matches) == 1


def test_ticket_assign_creates_notification_via_implicit_assigned_status(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    ticket = _create_ticket(api, auth_headers)
    dept_id = api.get("/admin/departments", headers=super_admin_headers).json()[0]["id"]

    r = api.patch(f"/tickets/{ticket['id']}/assign", json={"department_id": dept_id}, headers=super_admin_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "assigned"

    notifications = api.get("/notifications", headers=auth_headers).json()
    matches = [n for n in notifications if n["template_key"] == "ticket_status_changed"]
    assert len(matches) == 1
    assert matches[0]["payload"]["new_status"] == "assigned"


def test_admin_ticket_status_update_creates_notification(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    ticket = _create_ticket(api, auth_headers)

    r = api.patch(f"/admin/tickets/{ticket['id']}", json={"status": "closed"}, headers=super_admin_headers)
    assert r.status_code == 200

    notifications = api.get("/notifications", headers=auth_headers).json()
    matches = [n for n in notifications if n["template_key"] == "ticket_status_changed"]
    assert len(matches) == 1
    assert matches[0]["payload"]["new_status"] == "closed"


def test_admin_ticket_priority_only_update_creates_no_status_notification(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    ticket = _create_ticket(api, auth_headers)

    r = api.patch(f"/admin/tickets/{ticket['id']}", json={"priority": "urgent"}, headers=super_admin_headers)
    assert r.status_code == 200
    assert r.json()["priority"] == "urgent"

    notifications = api.get("/notifications", headers=auth_headers).json()
    assert not any(n["template_key"] == "ticket_status_changed" for n in notifications)
