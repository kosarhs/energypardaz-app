"""
Endpoint tests for the `tickets` module - spec §7 ("Tickets") and §8
("Support Tickets"). Covers ticket creation (with its opening message),
threaded replies, ownership visibility rules, and admin-only status/
department-routing RBAC.
"""

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.modules.departments.models import Department


def _any_department_id() -> str:
    db = SessionLocal()
    try:
        dept = db.query(Department).first()
        assert dept is not None, "Expected seeded departments to exist."
        return str(dept.id)
    finally:
        db.close()


def _create_ticket(api: TestClient, headers: dict, **overrides) -> dict:
    payload = {
        "subject": "Wrong amount charged on my last purchase",
        "category": "billing",
        "priority": "normal",
        "message": "I was charged 13,500 Toman but expected 12,000. Please check.",
    }
    payload.update(overrides)
    r = api.post("/tickets", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_create_ticket_includes_opening_message(api: TestClient, auth_headers: dict) -> None:
    ticket = _create_ticket(api, auth_headers)

    assert ticket["status"] == "open"
    assert ticket["department_id"] is None
    assert ticket["priority"] == "normal"
    assert len(ticket["messages"]) == 1
    assert ticket["messages"][0]["sender_type"] == "user"
    assert "13,500" in ticket["messages"][0]["message"]


def test_create_ticket_rejects_blank_subject(api: TestClient, auth_headers: dict) -> None:
    r = api.post(
        "/tickets",
        json={"subject": "   ", "category": "billing", "message": "hello"},
        headers=auth_headers,
    )
    assert r.status_code == 422


def test_list_tickets_only_shows_my_own(api: TestClient, auth_headers: dict, auth_headers_b: dict) -> None:
    mine = _create_ticket(api, auth_headers, subject="My ticket")
    _create_ticket(api, auth_headers_b, subject="Someone else's ticket")

    listed = api.get("/tickets", headers=auth_headers)
    assert listed.status_code == 200
    subjects = [t["subject"] for t in listed.json()]
    assert "My ticket" in subjects
    assert "Someone else's ticket" not in subjects
    assert any(t["id"] == mine["id"] for t in listed.json())


def test_cannot_view_or_reply_to_another_users_ticket(api: TestClient, auth_headers: dict, auth_headers_b: dict) -> None:
    ticket = _create_ticket(api, auth_headers)

    fetched = api.get(f"/tickets/{ticket['id']}", headers=auth_headers_b)
    assert fetched.status_code == 404

    reply = api.post(f"/tickets/{ticket['id']}/messages", json={"message": "sneaky reply"}, headers=auth_headers_b)
    assert reply.status_code == 404


def test_threaded_reply_from_owner_and_agent(api: TestClient, auth_headers: dict, support_agent_headers: dict) -> None:
    ticket = _create_ticket(api, auth_headers)

    user_reply = api.post(
        f"/tickets/{ticket['id']}/messages", json={"message": "Any update?"}, headers=auth_headers
    )
    assert user_reply.status_code == 201
    assert user_reply.json()["sender_type"] == "user"

    agent_reply = api.post(
        f"/tickets/{ticket['id']}/messages",
        json={"message": "Looking into it now.", "attachment_url": "https://files.local/screenshot.png"},
        headers=support_agent_headers,
    )
    assert agent_reply.status_code == 201
    assert agent_reply.json()["sender_type"] == "agent"
    assert agent_reply.json()["attachment_url"] == "https://files.local/screenshot.png"

    fetched = api.get(f"/tickets/{ticket['id']}", headers=auth_headers)
    assert fetched.status_code == 200
    messages = fetched.json()["messages"]
    assert [m["sender_type"] for m in messages] == ["user", "user", "agent"]


def test_support_agent_can_view_but_not_change_status(
    api: TestClient, auth_headers: dict, support_agent_headers: dict
) -> None:
    ticket = _create_ticket(api, auth_headers)

    viewed = api.get(f"/tickets/{ticket['id']}", headers=support_agent_headers)
    assert viewed.status_code == 200

    denied = api.patch(f"/tickets/{ticket['id']}/status", json={"status": "in_review"}, headers=support_agent_headers)
    assert denied.status_code == 403


def test_regular_user_cannot_change_status_or_assign(api: TestClient, auth_headers: dict) -> None:
    ticket = _create_ticket(api, auth_headers)
    dept_id = _any_department_id()

    status_denied = api.patch(f"/tickets/{ticket['id']}/status", json={"status": "in_review"}, headers=auth_headers)
    assert status_denied.status_code == 403

    assign_denied = api.patch(
        f"/tickets/{ticket['id']}/assign", json={"department_id": dept_id}, headers=auth_headers
    )
    assert assign_denied.status_code == 403


def test_dept_admin_can_change_status_and_assign_department(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    """
    Uses `super_admin_headers` (not `dept_admin_headers`) because this
    exercises arbitrary/cross-department assignment, which per spec §10
    is `super_admin`-only once `dept_admin` is department-scoped - see
    `test_rbac_separation.py` for the department-scoped `dept_admin`
    behavior specifically.
    """
    ticket = _create_ticket(api, auth_headers)
    dept_id = _any_department_id()

    status_update = api.patch(
        f"/tickets/{ticket['id']}/status", json={"status": "in_review"}, headers=super_admin_headers
    )
    assert status_update.status_code == 200
    assert status_update.json()["status"] == "in_review"

    assign = api.patch(
        f"/tickets/{ticket['id']}/assign", json={"department_id": dept_id}, headers=super_admin_headers
    )
    assert assign.status_code == 200
    assert assign.json()["department_id"] == dept_id
    assert assign.json()["status"] == "assigned"

    fetched = api.get(f"/tickets/{ticket['id']}", headers=auth_headers)
    assert fetched.json()["department_id"] == dept_id


def test_cannot_reassign_a_closed_ticket(api: TestClient, auth_headers: dict, super_admin_headers: dict) -> None:
    ticket = _create_ticket(api, auth_headers)
    dept_id = _any_department_id()

    api.patch(f"/tickets/{ticket['id']}/status", json={"status": "closed"}, headers=super_admin_headers)

    assign = api.patch(
        f"/tickets/{ticket['id']}/assign", json={"department_id": dept_id}, headers=super_admin_headers
    )
    assert assign.status_code == 409


def test_assign_to_nonexistent_department_is_404(api: TestClient, auth_headers: dict, super_admin_headers: dict) -> None:
    ticket = _create_ticket(api, auth_headers)

    assign = api.patch(
        f"/tickets/{ticket['id']}/assign",
        json={"department_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"},
        headers=super_admin_headers,
    )
    assert assign.status_code == 404


def test_tickets_require_authentication(api: TestClient) -> None:
    assert api.get("/tickets").status_code == 401
    assert api.post("/tickets", json={}).status_code == 401
