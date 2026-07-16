"""
Endpoint tests for the `wallet` module - spec §7 ("Wallet"). The pure
balance state-machine unit tests live in test_wallet_service.py; these
exercise the real HTTP endpoints (auth, ownership, mock-callback flow)
end to end.
"""

from fastapi.testclient import TestClient


def test_deposit_pending_then_mock_success_credits_exact_amount(api: TestClient, auth_headers: dict) -> None:
    initial = api.get("/wallet", headers=auth_headers)
    assert initial.status_code == 200
    assert initial.json()["balance"] == "0.00"

    deposit = api.post("/wallet/deposit", json={"amount": 50000}, headers=auth_headers)
    assert deposit.status_code == 201
    txn_id = deposit.json()["transaction"]["id"]
    assert deposit.json()["transaction"]["status"] == "pending"

    still_zero = api.get("/wallet", headers=auth_headers)
    assert still_zero.json()["balance"] == "0.00"

    confirm = api.post(f"/wallet/transactions/{txn_id}/mock-callback", json={"status": "success"}, headers=auth_headers)
    assert confirm.status_code == 200
    assert confirm.json()["wallet"]["balance"] == "50000.00"

    final = api.get("/wallet", headers=auth_headers)
    assert final.json()["balance"] == "50000.00"


def test_withdraw_more_than_balance_is_rejected(api: TestClient, auth_headers: dict) -> None:
    r = api.post("/wallet/withdraw", json={"amount": 1000}, headers=auth_headers)
    assert r.status_code == 409
    assert "exceeds available wallet balance" in r.json()["detail"]


def test_failed_withdraw_refunds_the_reserved_amount(api: TestClient, auth_headers: dict) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": 100000}, headers=auth_headers)
    api.post(
        f"/wallet/transactions/{deposit.json()['transaction']['id']}/mock-callback",
        json={"status": "success"},
        headers=auth_headers,
    )

    withdraw = api.post("/wallet/withdraw", json={"amount": 40000}, headers=auth_headers)
    assert withdraw.status_code == 201
    assert api.get("/wallet", headers=auth_headers).json()["balance"] == "60000.00"

    fail = api.post(
        f"/wallet/transactions/{withdraw.json()['transaction']['id']}/mock-callback",
        json={"status": "failed"},
        headers=auth_headers,
    )
    assert fail.status_code == 200
    assert fail.json()["wallet"]["balance"] == "100000.00"


def test_cannot_resolve_another_users_transaction(api: TestClient, auth_headers: dict, auth_headers_b: dict) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": 10000}, headers=auth_headers)
    txn_id = deposit.json()["transaction"]["id"]

    r = api.post(f"/wallet/transactions/{txn_id}/mock-callback", json={"status": "success"}, headers=auth_headers_b)
    assert r.status_code == 404
