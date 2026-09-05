"""
Endpoint tests for the admin-module features added on top of the initial
`admin` module: department agent-assignment, audit logging, user activity
history, ticket SLA/closed_at tracking, and the sales/support reports.

Uses `super_admin_headers` throughout (user/department management,
finance, pricing, and audit logs are all `super_admin`-only per spec §10 -
see `admin/router.py`'s module docstring and `test_admin_endpoints.py`'s
RBAC-matrix tests), except the support-report tests, which deliberately
keep `dept_admin_headers` to prove `dept_admin` still has that specific
permission.
"""

from fastapi.testclient import TestClient

from tests.conftest import random_phone


def _any_department_id(api: TestClient, admin_headers: dict) -> str:
    r = api.get("/admin/departments", headers=admin_headers)
    depts = r.json()
    assert depts
    return depts[0]["id"]


def _second_department_id(api: TestClient, admin_headers: dict, exclude_id: str) -> str:
    r = api.get("/admin/departments", headers=admin_headers)
    for d in r.json():
        if d["id"] != exclude_id:
            return d["id"]
    raise AssertionError("Expected at least two seeded departments.")


def _create_ticket(api: TestClient, headers: dict, **overrides) -> dict:
    payload = {
        "subject": "Test ticket",
        "category": "billing",
        "priority": "normal",
        "message": "Please help.",
    }
    payload.update(overrides)
    r = api.post("/tickets", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _create_and_pay_order(api: TestClient, headers: dict, kwh: int) -> dict:
    created = api.post(
        "/purchase/orders",
        json={
            "off_peak_kwh": kwh,
            "mid_peak_kwh": 0,
            "peak_kwh": 0,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
        headers=headers,
    )
    assert created.status_code == 201
    order_id = created.json()["id"]
    api.post(f"/purchase/orders/{order_id}/pay", headers=headers)
    confirm = api.post(f"/purchase/orders/{order_id}/mock-confirm-payment", json={"status": "paid"}, headers=headers)
    assert confirm.status_code == 200
    return confirm.json()


# ---------------------------------------------------------------------------
# Department agent-assignment
# ---------------------------------------------------------------------------


def test_assign_agent_to_department_and_list_agents(
    api: TestClient, auth_headers: dict, support_agent_headers: dict, super_admin_headers: dict
) -> None:
    agent_me = api.get("/users/me", headers=support_agent_headers).json()
    dept_id = _any_department_id(api, super_admin_headers)

    assign = api.patch(
        f"/admin/users/{agent_me['id']}", json={"department_id": dept_id}, headers=super_admin_headers
    )
    assert assign.status_code == 200
    assert assign.json()["department_id"] == dept_id

    agents = api.get(f"/admin/departments/{dept_id}/agents", headers=super_admin_headers)
    assert agents.status_code == 200
    assert any(a["id"] == agent_me["id"] for a in agents.json())


def test_can_assign_department_to_a_customer_for_customer_360(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    """Customer 360 architecture: customers CAN have department_id set
    (it represents ownership by that department, not a staff assignment)."""
    me = api.get("/users/me", headers=auth_headers).json()
    dept_id = _any_department_id(api, super_admin_headers)

    r = api.patch(f"/admin/users/{me['id']}", json={"department_id": dept_id}, headers=super_admin_headers)
    assert r.status_code == 200
    assert r.json()["department_id"] == dept_id


def test_can_clear_agents_department_assignment(
    api: TestClient, support_agent_headers: dict, super_admin_headers: dict
) -> None:
    agent_me = api.get("/users/me", headers=support_agent_headers).json()
    dept_id = _any_department_id(api, super_admin_headers)
    api.patch(f"/admin/users/{agent_me['id']}", json={"department_id": dept_id}, headers=super_admin_headers)

    cleared = api.patch(f"/admin/users/{agent_me['id']}", json={"department_id": None}, headers=super_admin_headers)
    assert cleared.status_code == 200
    assert cleared.json()["department_id"] is None


def test_assigning_role_and_department_together_is_allowed(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    me = api.get("/users/me", headers=auth_headers).json()
    dept_id = _any_department_id(api, super_admin_headers)

    r = api.patch(
        f"/admin/users/{me['id']}",
        json={"role": "support_agent", "department_id": dept_id},
        headers=super_admin_headers,
    )
    assert r.status_code == 200
    assert r.json()["role"] == "support_agent"
    assert r.json()["department_id"] == dept_id


# ---------------------------------------------------------------------------
# Audit logging + activity history
# ---------------------------------------------------------------------------


def test_updating_a_user_creates_an_audit_log_entry(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    me = api.get("/users/me", headers=auth_headers).json()

    api.patch(f"/admin/users/{me['id']}", json={"full_name": "Audited Name"}, headers=super_admin_headers)

    activity = api.get(f"/admin/users/{me['id']}/activity", headers=super_admin_headers)
    assert activity.status_code == 200
    entries = activity.json()
    assert any(e["action"] == "user.update" and e["entity_id"] == me["id"] for e in entries)
    match = next(e for e in entries if e["action"] == "user.update")
    assert match["meta"]["changes"]["full_name"]["new"] == "Audited Name"


def test_suspending_a_user_is_distinguishable_in_activity_from_edit(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    me = api.get("/users/me", headers=auth_headers).json()

    api.patch(f"/admin/users/{me['id']}", json={"is_active": False}, headers=super_admin_headers)
    api.patch(f"/admin/users/{me['id']}", json={"is_active": True}, headers=super_admin_headers)  # restore for other tests

    activity = api.get(f"/admin/users/{me['id']}/activity", headers=super_admin_headers)
    changes_seen = [e["meta"]["changes"] for e in activity.json() if "is_active" in e["meta"].get("changes", {})]
    assert any(c["is_active"] == {"old": True, "new": False} for c in changes_seen)
    assert any(c["is_active"] == {"old": False, "new": True} for c in changes_seen)


def test_audit_log_lists_actions_filterable_by_actor_and_action(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    name = f"AuditTarget {random_phone()[-6:]}"
    created = api.post("/admin/departments", json={"name": name}, headers=super_admin_headers)
    dept_id = created.json()["id"]

    admin_me = api.get("/users/me", headers=super_admin_headers).json()

    by_action = api.get("/admin/audit-logs", params={"action": "department.create"}, headers=super_admin_headers)
    assert by_action.status_code == 200
    assert any(e["entity_id"] == dept_id for e in by_action.json())

    by_actor = api.get("/admin/audit-logs", params={"actor_user_id": admin_me["id"]}, headers=super_admin_headers)
    assert any(e["entity_id"] == dept_id for e in by_actor.json())


def test_approving_withdrawal_is_audit_logged(api: TestClient, auth_headers: dict, super_admin_headers: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 50000}, headers=auth_headers)
    deposit_id = api.get("/wallet/transactions", headers=auth_headers).json()[0]["id"]
    api.post(f"/wallet/transactions/{deposit_id}/mock-callback", json={"status": "success"}, headers=auth_headers)
    withdraw = api.post("/wallet/withdraw", json={"amount": 10000}, headers=auth_headers)
    withdraw_id = withdraw.json()["transaction"]["id"]

    api.post(f"/admin/wallet-withdrawals/{withdraw_id}/approve", headers=super_admin_headers)

    logs = api.get(
        "/admin/audit-logs", params={"action": "wallet_withdrawal.approve", "entity_id": withdraw_id},
        headers=super_admin_headers,
    )
    assert len(logs.json()) == 1


# ---------------------------------------------------------------------------
# Ticket SLA + closed_at
# ---------------------------------------------------------------------------


def test_admin_can_set_sla_due_at(api: TestClient, auth_headers: dict, super_admin_headers: dict) -> None:
    ticket = _create_ticket(api, auth_headers)

    r = api.patch(
        f"/admin/tickets/{ticket['id']}", json={"sla_due_at": "2099-01-01T00:00:00Z"}, headers=super_admin_headers
    )
    assert r.status_code == 200
    assert r.json()["sla_due_at"] is not None
    assert r.json()["closed_at"] is None


def test_closing_a_ticket_sets_closed_at_and_reopening_clears_it(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    ticket = _create_ticket(api, auth_headers)

    closed = api.patch(f"/tickets/{ticket['id']}/status", json={"status": "closed"}, headers=super_admin_headers)
    assert closed.status_code == 200
    assert closed.json()["closed_at"] is not None

    reopened = api.patch(f"/tickets/{ticket['id']}/status", json={"status": "open"}, headers=super_admin_headers)
    assert reopened.status_code == 200
    assert reopened.json()["closed_at"] is None


def test_closing_via_admin_endpoint_also_sets_closed_at(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    ticket = _create_ticket(api, auth_headers)

    r = api.patch(f"/admin/tickets/{ticket['id']}", json={"status": "closed"}, headers=super_admin_headers)
    assert r.status_code == 200
    assert r.json()["closed_at"] is not None


# ---------------------------------------------------------------------------
# Sales report (super_admin only)
# ---------------------------------------------------------------------------


def test_sales_report_reflects_a_paid_order(api: TestClient, auth_headers: dict, super_admin_headers: dict) -> None:
    before = api.get("/admin/reports/sales", headers=super_admin_headers).json()

    _create_and_pay_order(api, auth_headers, kwh=6)  # 6 * 300 = 1800 Toman

    after = api.get("/admin/reports/sales", headers=super_admin_headers).json()
    assert after["paid_order_count"] == before["paid_order_count"] + 1
    assert float(after["total_revenue"]) == float(before["total_revenue"]) + 1800.0
    assert float(after["consumption"]["off_peak_kwh"]) == float(before["consumption"]["off_peak_kwh"]) + 6.0


def test_sales_report_date_filter_excludes_far_future_orders(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    _create_and_pay_order(api, auth_headers, kwh=2)

    far_future = api.get(
        "/admin/reports/sales", params={"date_from": "2999-01-01"}, headers=super_admin_headers
    ).json()
    assert far_future["paid_order_count"] == 0
    assert far_future["total_revenue"] == "0"


# ---------------------------------------------------------------------------
# Support report (dept_admin AND super_admin, per spec §8's
# "per-department performance report" note for dept_admin)
# ---------------------------------------------------------------------------


def test_support_report_counts_open_closed_and_department_breakdown(
    api: TestClient, auth_headers: dict, dept_admin_headers: dict, super_admin_headers: dict
) -> None:
    dept_id = _any_department_id(api, super_admin_headers)

    open_ticket = _create_ticket(api, auth_headers, subject="Open one")
    closed_ticket = _create_ticket(api, auth_headers, subject="Closed one")
    # Ticket setup uses super_admin (unrestricted) - the report READ below is what's under test for dept_admin.
    api.patch(
        f"/admin/tickets/{closed_ticket['id']}", json={"department_id": dept_id, "status": "closed"}, headers=super_admin_headers
    )

    report = api.get("/admin/reports/support", headers=dept_admin_headers).json()
    assert report["total_tickets"] >= 2
    assert report["closed_tickets"] >= 1
    assert report["open_tickets"] >= 1
    assert report["average_resolution_hours"] is not None
    assert any(row["department_id"] == dept_id for row in report["by_department"])


def test_support_report_flags_overdue_tickets(
    api: TestClient, auth_headers: dict, dept_admin_headers: dict, super_admin_headers: dict
) -> None:
    ticket = _create_ticket(api, auth_headers, subject="Overdue candidate")
    api.patch(f"/admin/tickets/{ticket['id']}", json={"sla_due_at": "2020-01-01T00:00:00Z"}, headers=super_admin_headers)

    report = api.get("/admin/reports/support", headers=dept_admin_headers).json()
    assert report["overdue_tickets"] >= 1


def test_support_report_date_filter_excludes_far_future_window(
    api: TestClient, auth_headers: dict, dept_admin_headers: dict
) -> None:
    _create_ticket(api, auth_headers)

    far_future = api.get(
        "/admin/reports/support", params={"date_from": "2999-01-01"}, headers=dept_admin_headers
    ).json()
    assert far_future["total_tickets"] == 0


# ---------------------------------------------------------------------------
# Report exports (Excel / PDF)
# ---------------------------------------------------------------------------


def test_export_sales_report_as_xlsx_has_real_zip_content(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    _create_and_pay_order(api, auth_headers, kwh=1)

    r = api.get("/admin/reports/sales/export", params={"format": "xlsx"}, headers=super_admin_headers)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert "sales_report.xlsx" in r.headers["content-disposition"]
    # .xlsx is a zip container - real files start with the "PK" zip magic bytes.
    assert r.content[:2] == b"PK"
    assert len(r.content) > 500


def test_export_sales_report_as_pdf_has_real_pdf_content(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    _create_and_pay_order(api, auth_headers, kwh=1)

    r = api.get("/admin/reports/sales/export", params={"format": "pdf"}, headers=super_admin_headers)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert "sales_report.pdf" in r.headers["content-disposition"]
    assert r.content[:5] == b"%PDF-"


def test_export_support_report_as_xlsx_and_pdf(api: TestClient, auth_headers: dict, dept_admin_headers: dict) -> None:
    _create_ticket(api, auth_headers)

    default_format = api.get("/admin/reports/support/export", headers=dept_admin_headers)
    assert default_format.status_code == 200
    assert default_format.content[:2] == b"PK"  # format defaults to xlsx

    explicit_pdf = api.get("/admin/reports/support/export", params={"format": "pdf"}, headers=dept_admin_headers)
    assert explicit_pdf.content[:5] == b"%PDF-"


def test_export_requires_admin_role(api: TestClient, auth_headers: dict) -> None:
    r = api.get("/admin/reports/sales/export", headers=auth_headers)
    assert r.status_code == 403


def test_export_rejects_unknown_format(api: TestClient, super_admin_headers: dict) -> None:
    r = api.get("/admin/reports/sales/export", params={"format": "csv"}, headers=super_admin_headers)
    assert r.status_code == 422


def test_dept_admin_is_forbidden_from_sales_report(api: TestClient, dept_admin_headers: dict) -> None:
    """Sales/revenue is financial data - kept with the rest of "finance" as super_admin-only, unlike the support report above."""
    assert api.get("/admin/reports/sales", headers=dept_admin_headers).status_code == 403
    assert api.get("/admin/reports/sales/export", headers=dept_admin_headers).status_code == 403


# ---------------------------------------------------------------------------
# Activity history - now covers BOTH "acted on" and "acted as admin"
# ---------------------------------------------------------------------------


def test_activity_history_also_shows_actions_the_staff_member_performed(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    admin_me = api.get("/users/me", headers=super_admin_headers).json()
    name = f"ActorCheck {random_phone()[-6:]}"
    created = api.post("/admin/departments", json={"name": name}, headers=super_admin_headers)
    dept_id = created.json()["id"]

    activity = api.get(f"/admin/users/{admin_me['id']}/activity", headers=super_admin_headers)
    assert activity.status_code == 200
    assert any(
        e["action"] == "department.create" and e["entity_id"] == dept_id and e["actor_user_id"] == admin_me["id"]
        for e in activity.json()
    )


def test_activity_history_still_shows_actions_taken_on_a_plain_customer(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    me = api.get("/users/me", headers=auth_headers).json()
    api.patch(f"/admin/users/{me['id']}", json={"company_name": "Some Co"}, headers=super_admin_headers)

    activity = api.get(f"/admin/users/{me['id']}/activity", headers=super_admin_headers)
    assert any(e["entity_id"] == me["id"] and e["action"] == "user.update" for e in activity.json())
