"""
Department-scoping tests for `dept_admin`/`support_agent`, per spec §10
("manage/view tickets ... within their department"). Companion to the
broader RBAC-matrix tests in `test_admin_endpoints.py`, which use
`dept_admin_headers`/`support_agent_headers` (no department assigned) to
prove the coarse role gate; these use `dept_admin_with_department_headers`
/`support_agent_with_department_headers` (from conftest.py) to prove the
finer department-scoping rule actually restricts access to ONE
department, not just "any staff department".

Covers both call sites that implement the identical scoping rule:
`admin/router.py`'s `GET/PATCH /admin/tickets` and `tickets/router.py`'s
`PATCH /tickets/{id}/status` + `/assign`.
"""

from fastapi.testclient import TestClient


def _create_ticket(api: TestClient, headers: dict, **overrides) -> dict:
    payload = {
        "subject": "Need help",
        "category": "billing",
        "priority": "normal",
        "message": "Please help.",
    }
    payload.update(overrides)
    r = api.post("/tickets", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------------------
# GET /admin/tickets - scoped listing
# ---------------------------------------------------------------------------


def test_dept_admin_only_sees_tickets_in_own_department(
    api: TestClient,
    auth_headers: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
    department_a: str,
    department_b: str,
) -> None:
    own_ticket = _create_ticket(api, auth_headers, subject="In my department")
    other_ticket = _create_ticket(api, auth_headers, subject="In another department")
    api.patch(f"/admin/tickets/{own_ticket['id']}", json={"department_id": department_a}, headers=super_admin_headers)
    api.patch(f"/admin/tickets/{other_ticket['id']}", json={"department_id": department_b}, headers=super_admin_headers)

    listed = api.get("/admin/tickets", headers=dept_admin_with_department_headers)
    assert listed.status_code == 200
    ids = [t["id"] for t in listed.json()]
    assert own_ticket["id"] in ids
    assert other_ticket["id"] not in ids


def test_support_agent_only_sees_tickets_in_own_department(
    api: TestClient,
    auth_headers: dict,
    support_agent_with_department_headers: dict,
    super_admin_headers: dict,
    department_a: str,
    department_b: str,
) -> None:
    own_ticket = _create_ticket(api, auth_headers, subject="In my department")
    other_ticket = _create_ticket(api, auth_headers, subject="In another department")
    api.patch(f"/admin/tickets/{own_ticket['id']}", json={"department_id": department_a}, headers=super_admin_headers)
    api.patch(f"/admin/tickets/{other_ticket['id']}", json={"department_id": department_b}, headers=super_admin_headers)

    listed = api.get("/admin/tickets", headers=support_agent_with_department_headers)
    ids = [t["id"] for t in listed.json()]
    assert own_ticket["id"] in ids
    assert other_ticket["id"] not in ids


def test_dept_admin_listing_includes_unassigned_tickets(
    api: TestClient, auth_headers: dict, dept_admin_with_department_headers: dict
) -> None:
    """
    Unassigned tickets (department_id IS NULL) must appear in a dept_admin's
    GET /admin/tickets inbox so they can discover and claim them.  This is
    consistent with `_require_ticket_department_access`, which already treats
    NULL as "claimable by any department member".  Once claimed (assigned to a
    specific department), only that department's members see it.
    """
    unassigned = _create_ticket(api, auth_headers, subject="Not yet routed")

    listed = api.get("/admin/tickets", headers=dept_admin_with_department_headers)
    assert listed.status_code == 200
    assert any(t["id"] == unassigned["id"] for t in listed.json())


def test_support_agent_listing_includes_unassigned_tickets(
    api: TestClient, auth_headers: dict, support_agent_with_department_headers: dict
) -> None:
    """Same inbox rule applies to support_agent: unassigned tickets are visible."""
    unassigned = _create_ticket(api, auth_headers, subject="Agent should see this")

    listed = api.get("/admin/tickets", headers=support_agent_with_department_headers)
    assert listed.status_code == 200
    assert any(t["id"] == unassigned["id"] for t in listed.json())


def test_unassigned_ticket_disappears_from_other_dept_inbox_after_assignment(
    api: TestClient,
    auth_headers: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
    department_b: str,
) -> None:
    """
    Once a previously-unassigned ticket is routed to department B, it must
    no longer appear in department A's inbox (the dept_admin fixture belongs
    to department A).
    """
    ticket = _create_ticket(api, auth_headers, subject="Claim then hide from A")

    # Confirm it's visible while still unassigned
    before = api.get("/admin/tickets", headers=dept_admin_with_department_headers)
    assert any(t["id"] == ticket["id"] for t in before.json())

    # Route to department B (a different department)
    api.patch(f"/admin/tickets/{ticket['id']}", json={"department_id": department_b}, headers=super_admin_headers)

    # Now department A's admin must NOT see it anymore
    after = api.get("/admin/tickets", headers=dept_admin_with_department_headers)
    assert not any(t["id"] == ticket["id"] for t in after.json())


def test_dept_admin_with_no_department_sees_nothing(api: TestClient, auth_headers: dict, dept_admin_headers: dict) -> None:
    _create_ticket(api, auth_headers)
    listed = api.get("/admin/tickets", headers=dept_admin_headers)
    assert listed.status_code == 200
    assert listed.json() == []


# ---------------------------------------------------------------------------
# PATCH /admin/tickets/{id} - scoped mutation
# ---------------------------------------------------------------------------


def test_dept_admin_can_update_ticket_in_own_department(
    api: TestClient,
    auth_headers: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
    department_a: str,
) -> None:
    ticket = _create_ticket(api, auth_headers)
    api.patch(f"/admin/tickets/{ticket['id']}", json={"department_id": department_a}, headers=super_admin_headers)

    updated = api.patch(
        f"/admin/tickets/{ticket['id']}", json={"priority": "urgent"}, headers=dept_admin_with_department_headers
    )
    assert updated.status_code == 200
    assert updated.json()["priority"] == "urgent"


def test_dept_admin_can_claim_an_unassigned_ticket_into_own_department(
    api: TestClient, auth_headers: dict, dept_admin_with_department_headers: dict, department_a: str
) -> None:
    ticket = _create_ticket(api, auth_headers)

    updated = api.patch(
        f"/admin/tickets/{ticket['id']}", json={"department_id": department_a}, headers=dept_admin_with_department_headers
    )
    assert updated.status_code == 200
    assert updated.json()["department_id"] == department_a
    assert updated.json()["status"] == "assigned"


def test_dept_admin_cannot_update_ticket_in_a_different_department(
    api: TestClient,
    auth_headers: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
    department_b: str,
) -> None:
    ticket = _create_ticket(api, auth_headers)
    api.patch(f"/admin/tickets/{ticket['id']}", json={"department_id": department_b}, headers=super_admin_headers)

    forbidden = api.patch(
        f"/admin/tickets/{ticket['id']}", json={"priority": "urgent"}, headers=dept_admin_with_department_headers
    )
    assert forbidden.status_code == 403


def test_dept_admin_cannot_transfer_ticket_to_a_different_department(
    api: TestClient, auth_headers: dict, dept_admin_with_department_headers: dict, department_a: str, department_b: str
) -> None:
    ticket = _create_ticket(api, auth_headers)
    # Claim into own department first, so the base access check passes...
    api.patch(f"/admin/tickets/{ticket['id']}", json={"department_id": department_a}, headers=dept_admin_with_department_headers)

    # ...but reassigning it OUT to a different department is a cross-department
    # transfer, which stays super_admin-only.
    transfer = api.patch(
        f"/admin/tickets/{ticket['id']}", json={"department_id": department_b}, headers=dept_admin_with_department_headers
    )
    assert transfer.status_code == 403


def test_support_agent_cannot_mutate_tickets_even_in_own_department(
    api: TestClient,
    auth_headers: dict,
    support_agent_with_department_headers: dict,
    super_admin_headers: dict,
    department_a: str,
) -> None:
    ticket = _create_ticket(api, auth_headers)
    api.patch(f"/admin/tickets/{ticket['id']}", json={"department_id": department_a}, headers=super_admin_headers)

    forbidden = api.patch(
        f"/admin/tickets/{ticket['id']}", json={"priority": "urgent"}, headers=support_agent_with_department_headers
    )
    assert forbidden.status_code == 403


# ---------------------------------------------------------------------------
# PATCH /tickets/{id}/status and /assign - the user-facing admin-only
# endpoints, same scoping rule as above.
# ---------------------------------------------------------------------------


def test_dept_admin_can_close_ticket_in_own_department_via_status_endpoint(
    api: TestClient,
    auth_headers: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
    department_a: str,
) -> None:
    ticket = _create_ticket(api, auth_headers)
    api.patch(f"/admin/tickets/{ticket['id']}", json={"department_id": department_a}, headers=super_admin_headers)

    closed = api.patch(
        f"/tickets/{ticket['id']}/status", json={"status": "closed"}, headers=dept_admin_with_department_headers
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"


def test_dept_admin_cannot_close_ticket_in_a_different_department_via_status_endpoint(
    api: TestClient,
    auth_headers: dict,
    dept_admin_with_department_headers: dict,
    super_admin_headers: dict,
    department_b: str,
) -> None:
    ticket = _create_ticket(api, auth_headers)
    api.patch(f"/admin/tickets/{ticket['id']}", json={"department_id": department_b}, headers=super_admin_headers)

    forbidden = api.patch(
        f"/tickets/{ticket['id']}/status", json={"status": "closed"}, headers=dept_admin_with_department_headers
    )
    assert forbidden.status_code == 403


def test_dept_admin_can_assign_unassigned_ticket_to_own_department_via_assign_endpoint(
    api: TestClient, auth_headers: dict, dept_admin_with_department_headers: dict, department_a: str
) -> None:
    ticket = _create_ticket(api, auth_headers)

    assigned = api.patch(
        f"/tickets/{ticket['id']}/assign", json={"department_id": department_a}, headers=dept_admin_with_department_headers
    )
    assert assigned.status_code == 200
    assert assigned.json()["department_id"] == department_a


def test_dept_admin_cannot_assign_ticket_to_a_different_department_via_assign_endpoint(
    api: TestClient, auth_headers: dict, dept_admin_with_department_headers: dict, department_b: str
) -> None:
    ticket = _create_ticket(api, auth_headers)

    forbidden = api.patch(
        f"/tickets/{ticket['id']}/assign", json={"department_id": department_b}, headers=dept_admin_with_department_headers
    )
    assert forbidden.status_code == 403


def test_super_admin_is_unrestricted_by_department_scoping(
    api: TestClient, auth_headers: dict, super_admin_headers: dict, department_a: str, department_b: str
) -> None:
    ticket = _create_ticket(api, auth_headers)
    api.patch(f"/admin/tickets/{ticket['id']}", json={"department_id": department_a}, headers=super_admin_headers)

    transferred = api.patch(
        f"/admin/tickets/{ticket['id']}", json={"department_id": department_b}, headers=super_admin_headers
    )
    assert transferred.status_code == 200
    assert transferred.json()["department_id"] == department_b
