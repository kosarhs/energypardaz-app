"""
Endpoint tests for the `admin` module - spec §7 ("Admin") and §8 ("Admin
Panel"). Covers the per-role RBAC matrix (see `admin/router.py`'s module
docstring: `super_admin` unrestricted, `dept_admin` scoped to
tickets/departments-read/support-report, `support_agent` view-only on
tickets, everyone else fully 403'd), user management, department CRUD,
admin-wide ticket oversight, admin-wide transaction viewing, wallet
withdrawal approve/reject, and pricing_config edits.

Most of these tests use `super_admin_headers` even where an older version
of this module allowed `dept_admin` too, since that's now the correct role
for exercising unrestricted user/department/finance/pricing behavior -
`test_dept_admin_admin_panel_access_matrix` (below) is what actually
proves `dept_admin`'s narrower access, and
`test_ticket_department_scoping.py` covers `dept_admin`/`support_agent`
ticket scoping specifically.
"""

from fastapi.testclient import TestClient

from tests.conftest import random_phone


def _create_ticket(api: TestClient, headers: dict, **overrides) -> dict:
    payload = {
        "subject": "Need help with my bill",
        "category": "billing",
        "priority": "normal",
        "message": "Can someone check my last invoice?",
    }
    payload.update(overrides)
    r = api.post("/tickets", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _any_department_id(api: TestClient, admin_headers: dict) -> str:
    r = api.get("/admin/departments", headers=admin_headers)
    assert r.status_code == 200
    depts = r.json()
    assert depts, "Expected seeded departments to exist."
    return depts[0]["id"]


# ---------------------------------------------------------------------------
# RBAC gating
# ---------------------------------------------------------------------------


def test_regular_customer_is_forbidden_from_every_admin_endpoint(api: TestClient, auth_headers: dict) -> None:
    assert api.get("/admin/users", headers=auth_headers).status_code == 403
    assert api.get("/admin/departments", headers=auth_headers).status_code == 403
    assert api.get("/admin/tickets", headers=auth_headers).status_code == 403
    assert api.get("/admin/transactions", headers=auth_headers).status_code == 403
    assert api.get("/admin/wallet-withdrawals", headers=auth_headers).status_code == 403
    assert api.get("/admin/pricing-config", headers=auth_headers).status_code == 403


def test_support_agent_admin_panel_access_matrix(api: TestClient, support_agent_headers: dict) -> None:
    """
    `support_agent` gets read-only ticket visibility (view/respond per
    §10) and read-only department listing (needed to label those tickets)
    - everything else in the admin module is 403. (`support_agent_headers`
    has no department assigned, so the ticket list here is legitimately
    empty rather than 403 - see `test_ticket_department_scoping.py` for
    scoped visibility with a real department.)
    """
    assert api.get("/admin/users", headers=support_agent_headers).status_code == 403
    assert api.get("/admin/departments", headers=support_agent_headers).status_code == 200
    assert api.post("/admin/departments", json={"name": "x"}, headers=support_agent_headers).status_code == 403
    assert api.get("/admin/tickets", headers=support_agent_headers).status_code == 200
    assert api.get("/admin/transactions", headers=support_agent_headers).status_code == 403
    assert api.get("/admin/wallet-withdrawals", headers=support_agent_headers).status_code == 403
    assert api.get("/admin/pricing-config", headers=support_agent_headers).status_code == 403
    assert api.get("/admin/reports/sales", headers=support_agent_headers).status_code == 403
    assert api.get("/admin/reports/support", headers=support_agent_headers).status_code == 403
    assert api.get("/admin/audit-logs", headers=support_agent_headers).status_code == 403


def test_unauthenticated_request_is_401_not_403(api: TestClient) -> None:
    assert api.get("/admin/users").status_code == 401


def test_dept_admin_admin_panel_access_matrix(api: TestClient, dept_admin_headers: dict) -> None:
    """
    `dept_admin` per spec §10 is scoped to "manage tickets + agents within
    their department" - NOT user/department management, finance, pricing,
    audit logs, or the sales report. It DOES keep the support report (§8:
    "per-department performance report").
    """
    assert api.get("/admin/users", headers=dept_admin_headers).status_code == 403
    assert api.get("/admin/departments", headers=dept_admin_headers).status_code == 200
    assert api.post("/admin/departments", json={"name": "x"}, headers=dept_admin_headers).status_code == 403
    assert api.get("/admin/tickets", headers=dept_admin_headers).status_code == 200
    assert api.get("/admin/transactions", headers=dept_admin_headers).status_code == 403
    assert api.get("/admin/wallet-withdrawals", headers=dept_admin_headers).status_code == 403
    assert api.get("/admin/pricing-config", headers=dept_admin_headers).status_code == 403
    assert api.get("/admin/reports/sales", headers=dept_admin_headers).status_code == 403
    assert api.get("/admin/reports/support", headers=dept_admin_headers).status_code == 200
    assert api.get("/admin/audit-logs", headers=dept_admin_headers).status_code == 403


def test_super_admin_full_admin_panel_access(api: TestClient, super_admin_headers: dict) -> None:
    assert api.get("/admin/users", headers=super_admin_headers).status_code == 200
    assert api.get("/admin/departments", headers=super_admin_headers).status_code == 200
    assert api.get("/admin/tickets", headers=super_admin_headers).status_code == 200
    assert api.get("/admin/transactions", headers=super_admin_headers).status_code == 200
    assert api.get("/admin/wallet-withdrawals", headers=super_admin_headers).status_code == 200
    assert api.get("/admin/pricing-config", headers=super_admin_headers).status_code == 200
    assert api.get("/admin/reports/sales", headers=super_admin_headers).status_code == 200
    assert api.get("/admin/reports/support", headers=super_admin_headers).status_code == 200
    assert api.get("/admin/audit-logs", headers=super_admin_headers).status_code == 200


# ---------------------------------------------------------------------------
# User management
# ---------------------------------------------------------------------------


def test_list_users_filters_by_search_and_role(api: TestClient, auth_headers: dict, super_admin_headers: dict, user_a: dict) -> None:
    listed = api.get("/admin/users", params={"search": user_a["phone"]}, headers=super_admin_headers)
    assert listed.status_code == 200
    assert any(u["phone_number"] == user_a["phone"] for u in listed.json())

    only_admins = api.get("/admin/users", params={"role": "dept_admin"}, headers=super_admin_headers)
    assert only_admins.status_code == 200
    assert all(u["role"] == "dept_admin" for u in only_admins.json())
    assert len(only_admins.json()) >= 1


def test_super_admin_can_edit_profile_and_suspend_user(api: TestClient, auth_headers: dict, user_a: dict, super_admin_headers: dict) -> None:
    me = api.get("/users/me", headers=auth_headers).json()

    edit = api.patch(
        f"/admin/users/{me['id']}", json={"full_name": "Edited By Admin"}, headers=super_admin_headers
    )
    assert edit.status_code == 200
    assert edit.json()["full_name"] == "Edited By Admin"
    assert edit.json()["is_active"] is True

    suspend = api.patch(f"/admin/users/{me['id']}", json={"is_active": False}, headers=super_admin_headers)
    assert suspend.status_code == 200
    assert suspend.json()["is_active"] is False

    # A suspended user's own token still decodes, but should be rejected -
    # any authenticated call should now 401.
    still_works = api.get("/users/me", headers=auth_headers)
    assert still_works.status_code == 401


def test_dept_admin_cannot_change_role_but_super_admin_can(
    api: TestClient, auth_headers: dict, dept_admin_headers: dict, super_admin_headers: dict
) -> None:
    """`dept_admin` is denied here for the broader reason that `/admin/users` is now `super_admin`-only entirely, not just the `role` field - see `test_dept_admin_admin_panel_access_matrix`."""
    me = api.get("/users/me", headers=auth_headers).json()

    denied = api.patch(f"/admin/users/{me['id']}", json={"role": "support_agent"}, headers=dept_admin_headers)
    assert denied.status_code == 403

    allowed = api.patch(f"/admin/users/{me['id']}", json={"role": "support_agent"}, headers=super_admin_headers)
    assert allowed.status_code == 200
    assert allowed.json()["role"] == "support_agent"


def test_admin_password_reset_invalidates_old_password_and_sets_new_one(
    api: TestClient, auth_headers: dict, user_a: dict, super_admin_headers: dict
) -> None:
    username = f"resetuser_{random_phone()[-9:]}"
    api.patch("/users/me", json={"username": username}, headers=auth_headers)
    api.post("/users/me/password", json={"new_password": "OldPassword123"}, headers=auth_headers)

    old_login = api.post("/auth/login", json={"username": username, "password": "OldPassword123"})
    assert old_login.status_code == 200

    me = api.get("/users/me", headers=auth_headers).json()
    reset = api.patch(
        f"/admin/users/{me['id']}", json={"new_password": "BrandNewPass456"}, headers=super_admin_headers
    )
    assert reset.status_code == 200

    old_fails = api.post("/auth/login", json={"username": username, "password": "OldPassword123"})
    assert old_fails.status_code == 401

    new_works = api.post("/auth/login", json={"username": username, "password": "BrandNewPass456"})
    assert new_works.status_code == 200


def test_update_nonexistent_user_is_404(api: TestClient, super_admin_headers: dict) -> None:
    r = api.patch(
        "/admin/users/3fa85f64-5717-4562-b3fc-2c963f66afa6", json={"full_name": "x"}, headers=super_admin_headers
    )
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Department management
# ---------------------------------------------------------------------------


def test_create_list_and_update_department(api: TestClient, super_admin_headers: dict) -> None:
    name = f"Test Dept {random_phone()[-6:]}"
    created = api.post("/admin/departments", json={"name": name}, headers=super_admin_headers)
    assert created.status_code == 201
    dept_id = created.json()["id"]

    listed = api.get("/admin/departments", headers=super_admin_headers)
    assert any(d["id"] == dept_id for d in listed.json())

    renamed = api.patch(f"/admin/departments/{dept_id}", json={"name": name + " Renamed"}, headers=super_admin_headers)
    assert renamed.status_code == 200
    assert renamed.json()["name"] == name + " Renamed"


def test_create_department_with_duplicate_name_is_conflict(api: TestClient, super_admin_headers: dict) -> None:
    name = f"Dup Dept {random_phone()[-6:]}"
    first = api.post("/admin/departments", json={"name": name}, headers=super_admin_headers)
    assert first.status_code == 201

    second = api.post("/admin/departments", json={"name": name}, headers=super_admin_headers)
    assert second.status_code == 409


def test_create_department_with_blank_name_is_rejected(api: TestClient, super_admin_headers: dict) -> None:
    r = api.post("/admin/departments", json={"name": "   "}, headers=super_admin_headers)
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# Ticket oversight (unrestricted, i.e. super_admin - see
# test_ticket_department_scoping.py for dept_admin/support_agent scoping)
# ---------------------------------------------------------------------------


def test_admin_sees_all_tickets_across_users(
    api: TestClient, auth_headers: dict, auth_headers_b: dict, super_admin_headers: dict
) -> None:
    t1 = _create_ticket(api, auth_headers, subject="Ticket from user A")
    t2 = _create_ticket(api, auth_headers_b, subject="Ticket from user B")

    listed = api.get("/admin/tickets", headers=super_admin_headers)
    assert listed.status_code == 200
    ids = [t["id"] for t in listed.json()]
    assert t1["id"] in ids
    assert t2["id"] in ids


def test_admin_can_set_priority_and_reassign_department(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    ticket = _create_ticket(api, auth_headers)
    dept_id = _any_department_id(api, super_admin_headers)

    updated = api.patch(
        f"/admin/tickets/{ticket['id']}", json={"priority": "urgent", "department_id": dept_id}, headers=super_admin_headers
    )
    assert updated.status_code == 200
    assert updated.json()["priority"] == "urgent"
    assert updated.json()["department_id"] == dept_id
    assert updated.json()["status"] == "assigned"


def test_admin_cannot_reassign_a_closed_ticket(api: TestClient, auth_headers: dict, super_admin_headers: dict) -> None:
    ticket = _create_ticket(api, auth_headers)
    dept_id = _any_department_id(api, super_admin_headers)

    api.patch(f"/admin/tickets/{ticket['id']}", json={"status": "closed"}, headers=super_admin_headers)

    reassign = api.patch(
        f"/admin/tickets/{ticket['id']}", json={"department_id": dept_id}, headers=super_admin_headers
    )
    assert reassign.status_code == 409


# ---------------------------------------------------------------------------
# Transaction viewing
# ---------------------------------------------------------------------------


def test_admin_transactions_shows_other_users_records_with_filters(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": 15000}, headers=auth_headers)
    txn_id = deposit.json()["transaction"]["id"]

    listed = api.get("/admin/transactions", headers=super_admin_headers)
    assert listed.status_code == 200
    assert any(t["related_id"] == txn_id for t in listed.json())

    filtered = api.get("/admin/transactions", params={"status": "success"}, headers=super_admin_headers)
    assert not any(t["related_id"] == txn_id for t in filtered.json())


# ---------------------------------------------------------------------------
# Wallet withdrawal approval / rejection
# ---------------------------------------------------------------------------


def test_approve_withdrawal_leaves_balance_deducted(api: TestClient, auth_headers: dict, super_admin_headers: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 100000}, headers=auth_headers)
    # No self-service resolution here - approve it via the admin flow only.
    deposit_id = api.get("/wallet/transactions", headers=auth_headers).json()[0]["id"]
    api.post(f"/wallet/transactions/{deposit_id}/mock-callback", json={"status": "success"}, headers=auth_headers)

    withdraw = api.post("/wallet/withdraw", json={"amount": 30000}, headers=auth_headers)
    withdraw_id = withdraw.json()["transaction"]["id"]
    assert api.get("/wallet", headers=auth_headers).json()["balance"] == "70000.00"

    pending_list = api.get("/admin/wallet-withdrawals", headers=super_admin_headers)
    assert any(w["id"] == withdraw_id for w in pending_list.json())

    approve = api.post(f"/admin/wallet-withdrawals/{withdraw_id}/approve", headers=super_admin_headers)
    assert approve.status_code == 200
    assert approve.json()["status"] == "success"
    # Approving a withdrawal doesn't refund - the money was already reserved/spent.
    assert api.get("/wallet", headers=auth_headers).json()["balance"] == "70000.00"


def test_reject_withdrawal_refunds_the_amount(api: TestClient, auth_headers: dict, super_admin_headers: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 100000}, headers=auth_headers)
    deposit_id = api.get("/wallet/transactions", headers=auth_headers).json()[0]["id"]
    api.post(f"/wallet/transactions/{deposit_id}/mock-callback", json={"status": "success"}, headers=auth_headers)

    withdraw = api.post("/wallet/withdraw", json={"amount": 30000}, headers=auth_headers)
    withdraw_id = withdraw.json()["transaction"]["id"]
    assert api.get("/wallet", headers=auth_headers).json()["balance"] == "70000.00"

    reject = api.post(f"/admin/wallet-withdrawals/{withdraw_id}/reject", headers=super_admin_headers)
    assert reject.status_code == 200
    assert reject.json()["status"] == "failed"
    assert api.get("/wallet", headers=auth_headers).json()["balance"] == "100000.00"


def test_cannot_resolve_a_withdrawal_twice(api: TestClient, auth_headers: dict, super_admin_headers: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 50000}, headers=auth_headers)
    deposit_id = api.get("/wallet/transactions", headers=auth_headers).json()[0]["id"]
    api.post(f"/wallet/transactions/{deposit_id}/mock-callback", json={"status": "success"}, headers=auth_headers)

    withdraw = api.post("/wallet/withdraw", json={"amount": 10000}, headers=auth_headers)
    withdraw_id = withdraw.json()["transaction"]["id"]

    api.post(f"/admin/wallet-withdrawals/{withdraw_id}/approve", headers=super_admin_headers)
    second = api.post(f"/admin/wallet-withdrawals/{withdraw_id}/approve", headers=super_admin_headers)
    assert second.status_code == 409


def test_approve_nonexistent_withdrawal_is_404(api: TestClient, super_admin_headers: dict) -> None:
    r = api.post(
        "/admin/wallet-withdrawals/3fa85f64-5717-4562-b3fc-2c963f66afa6/approve", headers=super_admin_headers
    )
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Pricing config
# ---------------------------------------------------------------------------


def test_get_and_update_pricing_config_changes_future_quotes(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    original = api.get("/admin/pricing-config", headers=super_admin_headers)
    assert original.status_code == 200
    original_rows = {row["key"]: row["value"] for row in original.json()}
    assert {"rate_off_peak", "rate_mid_peak", "rate_peak"} <= original_rows.keys()

    try:
        setup = {
            "rate_off_peak": {"rate": 300, "credit_rate": 330, "unit": "toman_per_kwh"},
            "rate_mid_peak": {"rate": 450, "credit_rate": 495, "unit": "toman_per_kwh"},
            "rate_peak": {"rate": 600, "credit_rate": 660, "unit": "toman_per_kwh"},
        }

        configured = api.patch(
            "/admin/pricing-config",
            json={"updates": setup},
            headers=super_admin_headers,
        )
        assert configured.status_code == 200

        baseline_quote = api.post(
            "/purchase/quote",
            json={"off_peak_kwh": 10, "mid_peak_kwh": 0, "peak_kwh": 0},
            headers=auth_headers,
        )
        assert baseline_quote.status_code == 200
        assert baseline_quote.json()["cash"]["total_price"] == "3000.00"
        assert baseline_quote.json()["credit"]["total_price"] == "3300.00"

        updated = api.patch(
            "/admin/pricing-config",
            json={"updates": {"rate_off_peak": {"rate": 350, "credit_rate": 385, "unit": "toman_per_kwh"}}},
            headers=super_admin_headers,
        )
        assert updated.status_code == 200

        changed_row = next(r for r in updated.json() if r["key"] == "rate_off_peak")
        assert changed_row["value"]["rate"] == 350
        assert changed_row["value"]["credit_rate"] == 385

        new_quote = api.post(
            "/purchase/quote",
            json={"off_peak_kwh": 10, "mid_peak_kwh": 0, "peak_kwh": 0},
            headers=auth_headers,
        )
        assert new_quote.status_code == 200
        assert new_quote.json()["cash"]["total_price"] == "3500.00"
        assert new_quote.json()["credit"]["total_price"] == "3850.00"

    finally:
        restore_updates = {key: value for key, value in original_rows.items() if key in {"rate_off_peak", "rate_mid_peak", "rate_peak"}}
        restored = api.patch("/admin/pricing-config", json={"updates": restore_updates}, headers=super_admin_headers)
        assert restored.status_code == 200

def test_admin_pricing_updates_cash_and_credit_quotes(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    updates = {
        "rate_off_peak": {"rate": 300, "credit_rate": 330, "unit": "toman_per_kwh"},
        "rate_mid_peak": {"rate": 450, "credit_rate": 495, "unit": "toman_per_kwh"},
        "rate_peak": {"rate": 600, "credit_rate": 660, "unit": "toman_per_kwh"},
    }

    updated = api.patch(
        "/admin/pricing-config",
        json={"updates": updates},
        headers=super_admin_headers,
    )
    assert updated.status_code == 200

    quote = api.post(
        "/purchase/quote",
        json={"off_peak_kwh": 10, "mid_peak_kwh": 10, "peak_kwh": 10},
        headers=auth_headers,
    )
    assert quote.status_code == 200

    body = quote.json()
    assert body["cash"]["total_price"] == "13500.00"
    assert body["credit"]["total_price"] == "14850.00"
def test_update_pricing_config_rejects_non_numeric_rate(api: TestClient, super_admin_headers: dict) -> None:
    r = api.patch(
        "/admin/pricing-config",
        json={"updates": {"rate_off_peak": {"rate": "not-a-number"}}},
        headers=super_admin_headers,
    )
    assert r.status_code == 422

    # confirm it was NOT corrupted by the rejected update
    unchanged = api.get("/admin/pricing-config", headers=super_admin_headers)
    row = next(r for r in unchanged.json() if r["key"] == "rate_off_peak")
    assert row["value"]["rate"] == 300


def test_update_pricing_config_can_introduce_a_new_key(api: TestClient, super_admin_headers: dict) -> None:
    r = api.patch(
        "/admin/pricing-config",
        json={"updates": {"test_custom_fee": {"rate": 99, "unit": "toman_flat"}}},
        headers=super_admin_headers,
    )
    assert r.status_code == 200
    assert any(row["key"] == "test_custom_fee" for row in r.json())


# ---------------------------------------------------------------------------
# System settings
# ---------------------------------------------------------------------------


def test_system_settings_is_super_admin_only(
    api: TestClient, auth_headers: dict, dept_admin_headers: dict, support_agent_headers: dict, super_admin_headers: dict
) -> None:
    assert api.get("/admin/settings", headers=auth_headers).status_code == 403
    assert api.get("/admin/settings", headers=support_agent_headers).status_code == 403
    assert api.get("/admin/settings", headers=dept_admin_headers).status_code == 403

    ok = api.get("/admin/settings", headers=super_admin_headers)
    assert ok.status_code == 200
    body = ok.json()
    assert {"app_name", "environment", "sms_provider", "payment_gateway", "price_engine_mode"} <= body.keys()

def test_update_pricing_config_supports_credit_rate(
    api: TestClient, super_admin_headers: dict
) -> None:
    before = api.get('/admin/pricing-config', headers=super_admin_headers)
    assert before.status_code == 200
    original_row = next(row for row in before.json() if row['key'] == 'rate_off_peak')
    original_value = original_row['value']

    r = api.patch(
        '/admin/pricing-config',
        json={
            'updates': {
                'rate_off_peak': {
                    'rate': 300,
                    'credit_rate': 330,
                    'unit': 'toman_per_kwh',
                }
            }
        },
        headers=super_admin_headers,
    )
    assert r.status_code == 200

    row = next(row for row in r.json() if row['key'] == 'rate_off_peak')
    assert row['value']['rate'] == 300
    assert row['value']['credit_rate'] == 330

    restore = api.patch(
        '/admin/pricing-config',
        json={'updates': {'rate_off_peak': original_value}},
        headers=super_admin_headers,
    )
    assert restore.status_code == 200

