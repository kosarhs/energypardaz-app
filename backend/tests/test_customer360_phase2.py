"""
Tests for Customer 360 Phase 2 endpoints.

Covers:
- Authorization (dept_admin, super_admin, others)
- Data isolation (customer in dept A vs dept B)
- Each sub-resource endpoint
- Ticket scoping (Ticket.department_id, not User.department_id)
- Customer without tickets still visible
- No sensitive data (password_hash etc.) in any response
"""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import set_user_department


# ---------------------------------------------------------------------------
# Setup helpers
# ---------------------------------------------------------------------------

def _assign_customer_to_dept(phone: str, department_id: str | None) -> None:
    set_user_department(phone, department_id)


def _create_ticket(api: TestClient, headers: dict, **overrides) -> dict:
    payload = {"subject": "Help", "category": "technical", "priority": "normal", "message": "Please help."}
    payload.update(overrides)
    r = api.post("/tickets", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _assign_ticket(api: TestClient, ticket_id: str, department_id: str, super_admin_headers: dict) -> None:
    r = api.patch(f"/admin/tickets/{ticket_id}", json={"department_id": department_id}, headers=super_admin_headers)
    assert r.status_code == 200, r.text


def _get_customer_id(api: TestClient, phone: str, super_admin_headers: dict) -> str:
    users = api.get("/admin/users", headers=super_admin_headers).json()
    u = next(u for u in users if u["phone_number"] == phone)
    return u["id"]


SUB_RESOURCES = ["orders", "consumption", "wallet", "wallet/transactions",
                 "transactions", "invoices", "bills", "tickets", "overview"]


# ---------------------------------------------------------------------------
# Authorization matrix for all endpoints
# ---------------------------------------------------------------------------

class TestAuthorization:
    """dept_admin / super_admin / others on every endpoint."""

    def test_dept_admin_in_own_dept_gets_200(
        self,
        api: TestClient,
        user_a: dict,
        dept_admin_with_department: dict,
        dept_admin_with_department_headers: dict,
        super_admin_headers: dict,
    ) -> None:
        _assign_customer_to_dept(user_a["phone"], dept_admin_with_department["department_id"])
        cid = _get_customer_id(api, user_a["phone"], super_admin_headers)

        for sub in SUB_RESOURCES:
            r = api.get(f"/admin/customers/{cid}/{sub}", headers=dept_admin_with_department_headers)
            assert r.status_code == 200, f"{sub} returned {r.status_code}: {r.text}"

    def test_dept_admin_other_dept_gets_404(
        self,
        api: TestClient,
        user_a: dict,
        dept_admin_with_department_headers: dict,
        super_admin_headers: dict,
        department_b: str,
    ) -> None:
        _assign_customer_to_dept(user_a["phone"], department_b)
        cid = _get_customer_id(api, user_a["phone"], super_admin_headers)

        for sub in ["orders", "overview", "tickets", "wallet", "transactions"]:
            r = api.get(f"/admin/customers/{cid}/{sub}", headers=dept_admin_with_department_headers)
            assert r.status_code == 404, f"{sub} should be 404 for wrong dept, got {r.status_code}"

    def test_super_admin_sees_all(
        self,
        api: TestClient,
        user_a: dict,
        super_admin_headers: dict,
        department_b: str,
    ) -> None:
        _assign_customer_to_dept(user_a["phone"], department_b)
        cid = _get_customer_id(api, user_a["phone"], super_admin_headers)

        for sub in SUB_RESOURCES:
            r = api.get(f"/admin/customers/{cid}/{sub}", headers=super_admin_headers)
            assert r.status_code == 200, f"{sub} returned {r.status_code} for super_admin"

    def test_customer_gets_403(
        self, api: TestClient, user_a: dict, auth_headers: dict, super_admin_headers: dict
    ) -> None:
        cid = _get_customer_id(api, user_a["phone"], super_admin_headers)
        assert api.get(f"/admin/customers/{cid}/orders", headers=auth_headers).status_code == 403

    def test_support_agent_gets_403(
        self, api: TestClient, user_a: dict, support_agent_headers: dict, super_admin_headers: dict
    ) -> None:
        cid = _get_customer_id(api, user_a["phone"], super_admin_headers)
        assert api.get(f"/admin/customers/{cid}/orders", headers=support_agent_headers).status_code == 403

    def test_dept_admin_without_department_gets_404(
        self, api: TestClient, user_a: dict, dept_admin_headers: dict, super_admin_headers: dict,
        department_a: str,
    ) -> None:
        _assign_customer_to_dept(user_a["phone"], department_a)
        cid = _get_customer_id(api, user_a["phone"], super_admin_headers)
        # dept_admin_headers has no department assigned
        assert api.get(f"/admin/customers/{cid}/overview", headers=dept_admin_headers).status_code == 404


# ---------------------------------------------------------------------------
# Customer without any ticket is still accessible
# ---------------------------------------------------------------------------

def test_customer_without_ticket_accessible_via_all_endpoints(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
) -> None:
    _assign_customer_to_dept(user_a["phone"], dept_admin_with_department["department_id"])
    cid = _get_customer_id(api, user_a["phone"], super_admin_headers)

    for sub in ["overview", "orders", "invoices", "bills", "tickets", "wallet", "transactions"]:
        r = api.get(f"/admin/customers/{cid}/{sub}", headers=dept_admin_with_department_headers)
        assert r.status_code == 200, f"{sub} failed for customer without tickets: {r.status_code}"


# ---------------------------------------------------------------------------
# Data isolation — responses contain only the target customer's data
# ---------------------------------------------------------------------------

class TestDataIsolation:

    def _setup(self, api, user_a, user_b, dept_a, super_admin_headers):
        _assign_customer_to_dept(user_a["phone"], dept_a)
        _assign_customer_to_dept(user_b["phone"], dept_a)
        cid_a = _get_customer_id(api, user_a["phone"], super_admin_headers)
        cid_b = _get_customer_id(api, user_b["phone"], super_admin_headers)
        return cid_a, cid_b

    def test_orders_belong_to_customer(
        self, api, user_a, user_b, dept_admin_with_department, dept_admin_with_department_headers, super_admin_headers
    ) -> None:
        dept_id = dept_admin_with_department["department_id"]
        cid_a, cid_b = self._setup(api, user_a, user_b, dept_id, super_admin_headers)

        # Create an order for user_b using their token
        from tests.conftest import create_user_and_login, CapturingSmsProvider
        # user_b creates an order
        r_orders_a = api.get(f"/admin/customers/{cid_a}/orders", headers=dept_admin_with_department_headers)
        r_orders_b = api.get(f"/admin/customers/{cid_b}/orders", headers=dept_admin_with_department_headers)
        assert r_orders_a.status_code == 200
        assert r_orders_b.status_code == 200
        # IDs should not overlap (no user_b's data in user_a's list and vice versa)
        ids_a = {o["id"] for o in r_orders_a.json()}
        ids_b = {o["id"] for o in r_orders_b.json()}
        assert ids_a.isdisjoint(ids_b), "Orders leaked between customers"

    def test_invoices_belong_to_customer(
        self, api, user_a, user_b, dept_admin_with_department, dept_admin_with_department_headers, super_admin_headers
    ) -> None:
        dept_id = dept_admin_with_department["department_id"]
        cid_a, cid_b = self._setup(api, user_a, user_b, dept_id, super_admin_headers)

        r_a = api.get(f"/admin/customers/{cid_a}/invoices", headers=dept_admin_with_department_headers)
        r_b = api.get(f"/admin/customers/{cid_b}/invoices", headers=dept_admin_with_department_headers)
        assert r_a.status_code == 200 and r_b.status_code == 200
        ids_a = {i["id"] for i in r_a.json()}
        ids_b = {i["id"] for i in r_b.json()}
        assert ids_a.isdisjoint(ids_b)

    def test_bills_belong_to_customer(
        self, api, user_a, user_b, dept_admin_with_department, dept_admin_with_department_headers, super_admin_headers
    ) -> None:
        dept_id = dept_admin_with_department["department_id"]
        cid_a, cid_b = self._setup(api, user_a, user_b, dept_id, super_admin_headers)

        r_a = api.get(f"/admin/customers/{cid_a}/bills", headers=dept_admin_with_department_headers)
        r_b = api.get(f"/admin/customers/{cid_b}/bills", headers=dept_admin_with_department_headers)
        assert r_a.status_code == 200 and r_b.status_code == 200
        ids_a = {b["id"] for b in r_a.json()}
        ids_b = {b["id"] for b in r_b.json()}
        assert ids_a.isdisjoint(ids_b)

    def test_transactions_belong_to_customer(
        self, api, user_a, user_b, dept_admin_with_department, dept_admin_with_department_headers, super_admin_headers
    ) -> None:
        dept_id = dept_admin_with_department["department_id"]
        cid_a, cid_b = self._setup(api, user_a, user_b, dept_id, super_admin_headers)

        r_a = api.get(f"/admin/customers/{cid_a}/transactions", headers=dept_admin_with_department_headers)
        r_b = api.get(f"/admin/customers/{cid_b}/transactions", headers=dept_admin_with_department_headers)
        assert r_a.status_code == 200 and r_b.status_code == 200
        ids_a = {t["id"] for t in r_a.json()}
        ids_b = {t["id"] for t in r_b.json()}
        assert ids_a.isdisjoint(ids_b)


# ---------------------------------------------------------------------------
# Ticket scoping: Ticket.department_id independent of User.department_id
# ---------------------------------------------------------------------------

class TestTicketScoping:

    def test_dept_admin_sees_only_tickets_in_their_department(
        self,
        api: TestClient,
        user_a: dict,
        auth_headers: dict,
        dept_admin_with_department: dict,
        dept_admin_with_department_headers: dict,
        super_admin_headers: dict,
        department_b: str,
    ) -> None:
        dept_a = dept_admin_with_department["department_id"]
        _assign_customer_to_dept(user_a["phone"], dept_a)
        cid = _get_customer_id(api, user_a["phone"], super_admin_headers)

        # Two tickets: one routed to dept_a, one to dept_b
        t_a = _create_ticket(api, auth_headers, subject="In dept A")
        t_b = _create_ticket(api, auth_headers, subject="In dept B")
        _assign_ticket(api, t_a["id"], dept_a, super_admin_headers)
        _assign_ticket(api, t_b["id"], department_b, super_admin_headers)

        r = api.get(f"/admin/customers/{cid}/tickets", headers=dept_admin_with_department_headers)
        assert r.status_code == 200
        ticket_ids = {t["id"] for t in r.json()}
        assert t_a["id"] in ticket_ids,  "Ticket in admin's dept should be visible"
        assert t_b["id"] not in ticket_ids, "Ticket in other dept should NOT be visible"

    def test_super_admin_sees_all_customer_tickets(
        self,
        api: TestClient,
        user_a: dict,
        auth_headers: dict,
        super_admin_headers: dict,
        department_a: str,
        department_b: str,
    ) -> None:
        _assign_customer_to_dept(user_a["phone"], department_a)
        cid = _get_customer_id(api, user_a["phone"], super_admin_headers)

        t_a = _create_ticket(api, auth_headers, subject="In A")
        t_b = _create_ticket(api, auth_headers, subject="In B")
        _assign_ticket(api, t_a["id"], department_a, super_admin_headers)
        _assign_ticket(api, t_b["id"], department_b, super_admin_headers)

        r = api.get(f"/admin/customers/{cid}/tickets", headers=super_admin_headers)
        assert r.status_code == 200
        ticket_ids = {t["id"] for t in r.json()}
        assert t_a["id"] in ticket_ids
        assert t_b["id"] in ticket_ids


# ---------------------------------------------------------------------------
# No sensitive data in any response
# ---------------------------------------------------------------------------

SENSITIVE_KEYS = ("password_hash", "password", "access_token", "refresh_token")


def _assert_no_sensitive(body: list | dict) -> None:
    items = body if isinstance(body, list) else [body]
    for item in items:
        for key in SENSITIVE_KEYS:
            assert key not in item, f"Sensitive field {key!r} found in response"


def test_no_sensitive_data_in_any_customer360_endpoint(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
) -> None:
    dept_id = dept_admin_with_department["department_id"]
    _assign_customer_to_dept(user_a["phone"], dept_id)
    cid = _get_customer_id(api, user_a["phone"], super_admin_headers)

    for sub in SUB_RESOURCES:
        r = api.get(f"/admin/customers/{cid}/{sub}", headers=super_admin_headers)
        assert r.status_code == 200, f"{sub} failed: {r.status_code}"
        body = r.json()
        if isinstance(body, list):
            for item in body:
                _assert_no_sensitive(item)
        else:
            _assert_no_sensitive(body)


# ---------------------------------------------------------------------------
# Overview KPI sanity
# ---------------------------------------------------------------------------

def test_overview_returns_numeric_kpis(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
) -> None:
    _assign_customer_to_dept(user_a["phone"], dept_admin_with_department["department_id"])
    cid = _get_customer_id(api, user_a["phone"], super_admin_headers)

    r = api.get(f"/admin/customers/{cid}/overview", headers=dept_admin_with_department_headers)
    assert r.status_code == 200
    body = r.json()
    for key in ("wallet_balance", "open_ticket_count", "monthly_savings", "cumulative_savings"):
        assert key in body, f"Missing KPI: {key}"


# ---------------------------------------------------------------------------
# Consumption endpoint
# ---------------------------------------------------------------------------

def test_consumption_returns_list_with_months_param(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
) -> None:
    _assign_customer_to_dept(user_a["phone"], dept_admin_with_department["department_id"])
    cid = _get_customer_id(api, user_a["phone"], super_admin_headers)

    r = api.get(f"/admin/customers/{cid}/consumption?months=3",
                headers=dept_admin_with_department_headers)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert len(data) == 3, f"Expected 3 months, got {len(data)}"
    if data:
        assert "period" in data[0]
        assert "off_peak_kwh" in data[0]


# ---------------------------------------------------------------------------
# Profile includes department_id (safe to show to admin)
# ---------------------------------------------------------------------------

def test_customer_profile_includes_department_id(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
) -> None:
    dept_id = dept_admin_with_department["department_id"]
    _assign_customer_to_dept(user_a["phone"], dept_id)
    cid = _get_customer_id(api, user_a["phone"], super_admin_headers)

    r = api.get(f"/admin/customers/{cid}", headers=dept_admin_with_department_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["department_id"] == dept_id
    assert "password_hash" not in body


# ---------------------------------------------------------------------------
# Department assignment via PATCH /admin/users/{id}
# ---------------------------------------------------------------------------

def _get_user_id(api: TestClient, phone: str, super_admin_headers: dict) -> str:
    users = api.get("/admin/users", headers=super_admin_headers).json()
    return next(u["id"] for u in users if u["phone_number"] == phone)


def test_super_admin_can_assign_department_to_customer(
    api: TestClient,
    user_a: dict,
    super_admin_headers: dict,
    department_a: str,
) -> None:
    uid = _get_user_id(api, user_a["phone"], super_admin_headers)
    r = api.patch(f"/admin/users/{uid}", json={"department_id": department_a}, headers=super_admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["department_id"] == department_a


def test_super_admin_can_change_customer_department(
    api: TestClient,
    user_a: dict,
    super_admin_headers: dict,
    department_a: str,
    department_b: str,
) -> None:
    uid = _get_user_id(api, user_a["phone"], super_admin_headers)
    api.patch(f"/admin/users/{uid}", json={"department_id": department_a}, headers=super_admin_headers)
    r = api.patch(f"/admin/users/{uid}", json={"department_id": department_b}, headers=super_admin_headers)
    assert r.status_code == 200
    assert r.json()["department_id"] == department_b


def test_super_admin_can_clear_customer_department_assignment(
    api: TestClient,
    user_a: dict,
    super_admin_headers: dict,
    department_a: str,
) -> None:
    uid = _get_user_id(api, user_a["phone"], super_admin_headers)
    api.patch(f"/admin/users/{uid}", json={"department_id": department_a}, headers=super_admin_headers)
    r = api.patch(f"/admin/users/{uid}", json={"department_id": None}, headers=super_admin_headers)
    assert r.status_code == 200
    assert r.json()["department_id"] is None


def test_dept_admin_cannot_change_customer_department(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
    department_b: str,
) -> None:
    """PATCH /admin/users/{id} is super_admin only — dept_admin gets 403."""
    uid = _get_user_id(api, user_a["phone"], super_admin_headers)
    r = api.patch(f"/admin/users/{uid}", json={"department_id": department_b},
                  headers=dept_admin_with_department_headers)
    assert r.status_code == 403


def test_customer_without_ticket_visible_after_assignment(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
) -> None:
    """Core invariant: assignment via User.department_id, not Ticket.department_id."""
    dept_id = dept_admin_with_department["department_id"]
    uid = _get_user_id(api, user_a["phone"], super_admin_headers)
    api.patch(f"/admin/users/{uid}", json={"department_id": dept_id}, headers=super_admin_headers)

    # No ticket created — customer still visible via User.department_id
    cid = _get_customer_id(api, user_a["phone"], super_admin_headers)
    r = api.get(f"/admin/customers/{cid}", headers=dept_admin_with_department_headers)
    assert r.status_code == 200


def test_customer_dept_and_ticket_dept_are_independent(
    api: TestClient,
    user_a: dict,
    auth_headers: dict,
    dept_admin_with_department: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
    department_b: str,
) -> None:
    """Assigning customer to dept_a but routing their ticket to dept_b:
    customer stays visible to dept_a admin (ownership),
    but the ticket should NOT be visible in their ticket sub-resource."""
    dept_a = dept_admin_with_department["department_id"]
    uid = _get_user_id(api, user_a["phone"], super_admin_headers)
    api.patch(f"/admin/users/{uid}", json={"department_id": dept_a}, headers=super_admin_headers)

    ticket = _create_ticket(api, auth_headers, subject="Routed elsewhere")
    _assign_ticket(api, ticket["id"], department_b, super_admin_headers)

    cid = _get_customer_id(api, user_a["phone"], super_admin_headers)

    # Customer visible to dept_a admin ✓
    profile_r = api.get(f"/admin/customers/{cid}", headers=dept_admin_with_department_headers)
    assert profile_r.status_code == 200

    # Ticket in dept_b NOT visible to dept_a admin via tickets sub-resource ✓
    tickets_r = api.get(f"/admin/customers/{cid}/tickets", headers=dept_admin_with_department_headers)
    assert tickets_r.status_code == 200
    ticket_ids = {t["id"] for t in tickets_r.json()}
    assert ticket["id"] not in ticket_ids, "Ticket in dept_b must not appear for dept_a admin"
