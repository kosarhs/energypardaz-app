"""Endpoint tests for the `users/me` (profile) module - spec §7 ("Profile")."""

from fastapi.testclient import TestClient

from tests.conftest import random_phone


def test_get_me_without_token_is_unauthorized(api: TestClient) -> None:
    r = api.get("/users/me")
    assert r.status_code == 401


def test_get_and_patch_my_profile_happy_path(api: TestClient, auth_headers: dict) -> None:
    me = api.get("/users/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["full_name"] is None
    assert me.json()["marketing_opt_in"] is True  # default, per spec §6

    patch = api.patch(
        "/users/me",
        json={"full_name": "Test Factory Co.", "company_name": "Test Factory Co. Ltd"},
        headers=auth_headers,
    )
    assert patch.status_code == 200
    assert patch.json()["full_name"] == "Test Factory Co."
    assert patch.json()["company_name"] == "Test Factory Co. Ltd"

    # A field not mentioned in the PATCH body must remain untouched.
    again = api.get("/users/me", headers=auth_headers)
    assert again.json()["company_name"] == "Test Factory Co. Ltd"


def test_patch_me_with_duplicate_username_is_conflict(
    api: TestClient, auth_headers: dict, auth_headers_b: dict
) -> None:
    # Randomized per run - this hits the real persistent dev DB, so a fixed
    # literal here would only work once and then falsely "fail" on every
    # later run because the username from the previous run is still taken.
    unique_username = f"dup_{random_phone()[-9:]}"

    taken = api.patch("/users/me", json={"username": unique_username}, headers=auth_headers)
    assert taken.status_code == 200

    clash = api.patch("/users/me", json={"username": unique_username}, headers=auth_headers_b)
    assert clash.status_code == 409


def test_update_notification_preferences_toggles_marketing_opt_in(api: TestClient, auth_headers: dict) -> None:
    opt_out = api.patch("/users/me/notification-preferences", json={"marketing_opt_in": False}, headers=auth_headers)
    assert opt_out.status_code == 200
    assert opt_out.json()["marketing_opt_in"] is False
    assert api.get("/users/me", headers=auth_headers).json()["marketing_opt_in"] is False

    opt_back_in = api.patch("/users/me/notification-preferences", json={"marketing_opt_in": True}, headers=auth_headers)
    assert opt_back_in.status_code == 200
    assert opt_back_in.json()["marketing_opt_in"] is True


def test_update_notification_preferences_requires_auth(api: TestClient) -> None:
    r = api.patch("/users/me/notification-preferences", json={"marketing_opt_in": False})
    assert r.status_code == 401


def test_set_password_requires_current_password_once_one_exists(api: TestClient, auth_headers: dict) -> None:
    first = api.post("/users/me/password", json={"new_password": "first-password-1"}, headers=auth_headers)
    assert first.status_code == 200
    assert api.get("/users/me", headers=auth_headers).json()["has_password"] is True

    missing_current = api.post("/users/me/password", json={"new_password": "second-password-2"}, headers=auth_headers)
    assert missing_current.status_code == 401

    wrong_current = api.post(
        "/users/me/password",
        json={"current_password": "not-the-real-one", "new_password": "second-password-2"},
        headers=auth_headers,
    )
    assert wrong_current.status_code == 401

    correct = api.post(
        "/users/me/password",
        json={"current_password": "first-password-1", "new_password": "second-password-2"},
        headers=auth_headers,
    )
    assert correct.status_code == 200
