"""Endpoint tests for the `bills` module - spec §7 ("Bills")."""

from fastapi.testclient import TestClient


def test_create_list_update_delete_bill_happy_path(api: TestClient, auth_headers: dict) -> None:
    created = api.post(
        "/bills", json={"label": "Factory 1", "subscription_id": "SUB-001"}, headers=auth_headers
    )
    assert created.status_code == 201
    bill_id = created.json()["id"]
    assert created.json()["is_active"] is True

    listed = api.get("/bills", headers=auth_headers)
    assert listed.status_code == 200
    assert any(b["id"] == bill_id for b in listed.json())

    updated = api.patch(f"/bills/{bill_id}", json={"label": "Factory 1 - Renamed"}, headers=auth_headers)
    assert updated.status_code == 200
    assert updated.json()["label"] == "Factory 1 - Renamed"

    deleted = api.delete(f"/bills/{bill_id}", headers=auth_headers)
    assert deleted.status_code == 200

    after_delete = api.get("/bills", headers=auth_headers)
    assert all(b["id"] != bill_id for b in after_delete.json())


def test_cannot_access_or_modify_another_users_bill(api: TestClient, auth_headers: dict, auth_headers_b: dict) -> None:
    created = api.post(
        "/bills", json={"label": "Owner A's bill", "subscription_id": "SUB-A"}, headers=auth_headers
    )
    bill_id = created.json()["id"]

    patch_attempt = api.patch(f"/bills/{bill_id}", json={"label": "hijacked"}, headers=auth_headers_b)
    assert patch_attempt.status_code == 404

    delete_attempt = api.delete(f"/bills/{bill_id}", headers=auth_headers_b)
    assert delete_attempt.status_code == 404

    # The bill must be completely unaffected by user B's attempts.
    check = api.get("/bills", headers=auth_headers)
    matching = [b for b in check.json() if b["id"] == bill_id]
    assert len(matching) == 1
    assert matching[0]["label"] == "Owner A's bill"


def test_create_bill_with_blank_label_is_rejected(api: TestClient, auth_headers: dict) -> None:
    r = api.post("/bills", json={"label": "   ", "subscription_id": "SUB-002"}, headers=auth_headers)
    assert r.status_code == 422
