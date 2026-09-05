"""
Tests for Customer 360 endpoints - GET /admin/customers[/{id}].

Architecture: Customer ownership is determined by User.department_id, NOT by
Ticket.department_id.  A customer is visible to a dept_admin only when
their User.department_id == admin's department_id.

Covers the required security/scoping scenarios:
1. dept_admin sees customer assigned to their own department.
2. dept_admin does NOT see customer assigned to a different department.
3. dept_admin without department_id sees nobody.
4. super_admin sees all customers.
5. Customer WITH department_id but WITHOUT any Ticket is still visible (key test).
6. Staff users never appear in /admin/customers.
7. password_hash never in any response.
8. Customer assigned to dept B is 404 for dept_admin of dept A.
9. Other roles (customer, support_agent) get 403.
10. Customers never appear in /admin/departments/{id}/agents.
"""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import SessionLocal, set_user_department
from app.modules.users.models import User, UserRole


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _assign_customer_to_dept(phone: str, department_id: str | None) -> None:
    """Directly sets User.department_id for a customer account."""
    set_user_department(phone, department_id)


def _create_ticket(api: TestClient, headers: dict, **overrides) -> dict:
    payload = {"subject": "Help", "category": "technical", "priority": "normal", "message": "Please help."}
    payload.update(overrides)
    r = api.post("/tickets", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _assign_ticket_to_dept(api: TestClient, ticket_id: str, department_id: str, super_admin_headers: dict) -> None:
    r = api.patch(f"/admin/tickets/{ticket_id}", json={"department_id": department_id}, headers=super_admin_headers)
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------------------
# Test 1: dept_admin sees customer assigned to their own department
# ---------------------------------------------------------------------------

def test_dept_admin_sees_customer_in_own_department(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department: dict,
    dept_admin_with_department_headers: dict,
) -> None:
    _assign_customer_to_dept(user_a["phone"], dept_admin_with_department["department_id"])

    r = api.get("/admin/customers", headers=dept_admin_with_department_headers)
    assert r.status_code == 200
    phones = [c["phone_number"] for c in r.json()]
    assert user_a["phone"] in phones


# ---------------------------------------------------------------------------
# Test 2: dept_admin does NOT see customer assigned to a different department
# ---------------------------------------------------------------------------

def test_dept_admin_cannot_see_customer_in_different_department(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department_headers: dict,
    department_b: str,
) -> None:
    # Assign customer to dept_b — admin is in dept_a
    _assign_customer_to_dept(user_a["phone"], department_b)

    r = api.get("/admin/customers", headers=dept_admin_with_department_headers)
    assert r.status_code == 200
    phones = [c["phone_number"] for c in r.json()]
    assert user_a["phone"] not in phones


# ---------------------------------------------------------------------------
# Test 3: dept_admin without department_id sees nobody
# ---------------------------------------------------------------------------

def test_dept_admin_without_department_sees_no_customers(
    api: TestClient,
    user_a: dict,
    dept_admin_headers: dict,
    department_a: str,
) -> None:
    # customer assigned to dept_a, but admin has no department
    _assign_customer_to_dept(user_a["phone"], department_a)

    r = api.get("/admin/customers", headers=dept_admin_headers)
    assert r.status_code == 200
    assert r.json() == []


# ---------------------------------------------------------------------------
# Test 4: super_admin sees all customers
# ---------------------------------------------------------------------------

def test_super_admin_sees_all_customers(
    api: TestClient,
    user_a: dict,
    user_b: dict,
    super_admin_headers: dict,
    department_a: str,
    department_b: str,
) -> None:
    _assign_customer_to_dept(user_a["phone"], department_a)
    _assign_customer_to_dept(user_b["phone"], department_b)

    r = api.get("/admin/customers", headers=super_admin_headers)
    assert r.status_code == 200
    phones = [c["phone_number"] for c in r.json()]
    assert user_a["phone"] in phones
    assert user_b["phone"] in phones


# ---------------------------------------------------------------------------
# Test 5 (KEY): Customer WITH department_id but WITHOUT any Ticket is visible
# ---------------------------------------------------------------------------

def test_customer_without_ticket_but_with_department_is_visible(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department: dict,
    dept_admin_with_department_headers: dict,
) -> None:
    """This is the primary motivation for moving away from Ticket-based scope."""
    # Assign customer directly — no ticket created at all
    _assign_customer_to_dept(user_a["phone"], dept_admin_with_department["department_id"])

    # Verify no tickets exist for this customer (optional sanity check)
    # The important assertion is below:
    r = api.get("/admin/customers", headers=dept_admin_with_department_headers)
    assert r.status_code == 200
    phones = [c["phone_number"] for c in r.json()]
    assert user_a["phone"] in phones, "Customer without a ticket should still appear after department assignment"


# ---------------------------------------------------------------------------
# Test 6: Staff users never appear in /admin/customers
# ---------------------------------------------------------------------------

def test_staff_users_not_in_customer_360_list(
    api: TestClient,
    super_admin_headers: dict,
    dept_admin_headers: dict,
    support_agent_headers: dict,
) -> None:
    r = api.get("/admin/customers", headers=super_admin_headers)
    assert r.status_code == 200
    for c in r.json():
        assert c["role"] == "customer", f"Non-customer role {c['role']!r} found in /admin/customers"


# ---------------------------------------------------------------------------
# Test 7: password_hash never in response
# ---------------------------------------------------------------------------

def test_customer_list_never_exposes_password_hash(
    api: TestClient,
    super_admin_headers: dict,
) -> None:
    r = api.get("/admin/customers", headers=super_admin_headers)
    assert r.status_code == 200
    for c in r.json():
        assert "password_hash" not in c
        assert "password" not in c


def test_customer_detail_never_exposes_password_hash(
    api: TestClient,
    user_a: dict,
    super_admin_headers: dict,
    department_a: str,
) -> None:
    _assign_customer_to_dept(user_a["phone"], department_a)
    customers = api.get("/admin/customers", headers=super_admin_headers).json()
    assert customers
    r = api.get(f"/admin/customers/{customers[0]['id']}", headers=super_admin_headers)
    assert r.status_code == 200
    assert "password_hash" not in r.json()
    assert "password" not in r.json()


# ---------------------------------------------------------------------------
# Test 8: Customer in dept B → 404 for dept_admin of dept A
# ---------------------------------------------------------------------------

def test_dept_admin_gets_404_for_customer_in_different_department(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
    department_b: str,
) -> None:
    _assign_customer_to_dept(user_a["phone"], department_b)

    # Find customer_id via super_admin
    all_customers = api.get("/admin/customers", headers=super_admin_headers).json()
    target = next((c for c in all_customers if c["phone_number"] == user_a["phone"]), None)
    assert target is not None

    r = api.get(f"/admin/customers/{target['id']}", headers=dept_admin_with_department_headers)
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Test 9: Non-admin roles get 403
# ---------------------------------------------------------------------------

def test_customer_360_requires_admin_role(
    api: TestClient,
    auth_headers: dict,
    support_agent_headers: dict,
) -> None:
    # regular customer
    assert api.get("/admin/customers", headers=auth_headers).status_code == 403
    # support_agent is not in CUSTOMER_360_ROLES
    assert api.get("/admin/customers", headers=support_agent_headers).status_code == 403


# ---------------------------------------------------------------------------
# Test 10: Customers never appear in /admin/departments/{id}/agents
# ---------------------------------------------------------------------------

def test_customers_not_in_department_agents_list(
    api: TestClient,
    user_a: dict,
    super_admin_headers: dict,
    department_a: str,
) -> None:
    # Assign customer to department_a
    _assign_customer_to_dept(user_a["phone"], department_a)

    r = api.get(f"/admin/departments/{department_a}/agents", headers=super_admin_headers)
    assert r.status_code == 200
    phones = [u["phone_number"] for u in r.json()]
    assert user_a["phone"] not in phones, "Customer should NOT appear in agents list"


# ---------------------------------------------------------------------------
# Test: super_admin can access customer profile directly
# ---------------------------------------------------------------------------

def test_super_admin_can_get_customer_profile(
    api: TestClient,
    user_a: dict,
    super_admin_headers: dict,
    department_a: str,
) -> None:
    _assign_customer_to_dept(user_a["phone"], department_a)
    customers = api.get("/admin/customers", headers=super_admin_headers).json()
    target = next(c for c in customers if c["phone_number"] == user_a["phone"])
    r = api.get(f"/admin/customers/{target['id']}", headers=super_admin_headers)
    assert r.status_code == 200
    assert r.json()["phone_number"] == user_a["phone"]


# ---------------------------------------------------------------------------
# Test: PATCH /admin/users/{id} can now assign department_id to a customer
# ---------------------------------------------------------------------------

def test_super_admin_can_assign_department_to_customer(
    api: TestClient,
    user_a: dict,
    super_admin_headers: dict,
    department_a: str,
) -> None:
    # Get the customer's ID
    customers = api.get("/admin/customers", headers=super_admin_headers).json()
    # Find user_a or use the PATCH endpoint directly
    r = api.get("/admin/users", headers=super_admin_headers)
    assert r.status_code == 200
    target = next(u for u in r.json() if u["phone_number"] == user_a["phone"])

    patch_r = api.patch(
        f"/admin/users/{target['id']}",
        json={"department_id": department_a},
        headers=super_admin_headers,
    )
    assert patch_r.status_code == 200, patch_r.text
    assert patch_r.json()["department_id"] == department_a

    # Customer should now appear in Customer 360
    customers_after = api.get("/admin/customers", headers=super_admin_headers).json()
    phones_after = [c["phone_number"] for c in customers_after]
    assert user_a["phone"] in phones_after


# ---------------------------------------------------------------------------
# Test: Customer with NULL department_id not visible to any dept_admin
# ---------------------------------------------------------------------------

def test_unassigned_customer_not_visible_to_dept_admin(
    api: TestClient,
    user_a: dict,
    dept_admin_with_department_headers: dict,
) -> None:
    # Ensure user_a has no department
    _assign_customer_to_dept(user_a["phone"], None)

    r = api.get("/admin/customers", headers=dept_admin_with_department_headers)
    assert r.status_code == 200
    phones = [c["phone_number"] for c in r.json()]
    assert user_a["phone"] not in phones
