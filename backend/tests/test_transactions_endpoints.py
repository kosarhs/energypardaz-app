"""
Endpoint tests for the `transactions` module - spec §7 ("Transactions") and
§8 ("every success/failure logged with gateway reference,
searchable/exportable"). Also exercises the wiring in `wallet`/`purchase`
that actually populates `payment_transactions`, since there's no other way
to get real data into this endpoint.
"""

from fastapi.testclient import TestClient


def _create_paid_order(api: TestClient, headers: dict, kwh: int = 1) -> str:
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
    pay = api.post(f"/purchase/orders/{order_id}/pay", headers=headers)
    assert pay.status_code == 200
    return order_id


def test_wallet_deposit_creates_pending_transaction_with_gateway_info(api: TestClient, auth_headers: dict) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": 20000}, headers=auth_headers)
    assert deposit.status_code == 201

    listed = api.get("/transactions", headers=auth_headers)
    assert listed.status_code == 200
    matches = [t for t in listed.json() if t["related_type"] == "wallet_topup"]
    assert len(matches) == 1
    txn = matches[0]
    assert txn["amount"] == "20000.00"
    assert txn["gateway"] == "mock"
    assert txn["gateway_ref"].startswith("MOCK-")
    assert txn["status"] == "pending"


def test_resolving_wallet_deposit_updates_transaction_status(api: TestClient, auth_headers: dict) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": 30000}, headers=auth_headers)
    wallet_txn_id = deposit.json()["transaction"]["id"]

    api.post(f"/wallet/transactions/{wallet_txn_id}/mock-callback", json={"status": "success"}, headers=auth_headers)

    success_only = api.get("/transactions", params={"status": "success"}, headers=auth_headers)
    assert success_only.status_code == 200
    assert any(t["related_id"] == wallet_txn_id and t["amount"] == "30000.00" for t in success_only.json())

    pending_only = api.get("/transactions", params={"status": "pending"}, headers=auth_headers)
    assert not any(t["related_id"] == wallet_txn_id for t in pending_only.json())


def test_order_payment_creates_transaction_record(api: TestClient, auth_headers: dict) -> None:
    order_id = _create_paid_order(api, auth_headers, kwh=4)  # 4 * 300 = 1200 Toman

    listed = api.get("/transactions", headers=auth_headers)
    matches = [t for t in listed.json() if t["related_type"] == "order_payment" and t["related_id"] == order_id]
    assert len(matches) == 1
    assert matches[0]["amount"] == "1200.00"
    assert matches[0]["gateway"] == "mock"
    assert matches[0]["status"] == "pending"


def test_filter_by_gateway(api: TestClient, auth_headers: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 5000}, headers=auth_headers)

    mock_gateway = api.get("/transactions", params={"gateway": "mock"}, headers=auth_headers)
    assert mock_gateway.status_code == 200
    assert len(mock_gateway.json()) >= 1

    other_gateway = api.get("/transactions", params={"gateway": "zarinpal"}, headers=auth_headers)
    assert other_gateway.status_code == 200
    assert other_gateway.json() == []


def test_filter_by_date_range(api: TestClient, auth_headers: dict) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": 7000}, headers=auth_headers)
    txn_id = deposit.json()["transaction"]["id"]

    future_only = api.get("/transactions", params={"date_from": "2999-01-01"}, headers=auth_headers)
    assert future_only.status_code == 200
    assert not any(t["related_id"] == txn_id for t in future_only.json())

    past_to_now = api.get("/transactions", params={"date_from": "2020-01-01", "date_to": "2999-01-01"}, headers=auth_headers)
    assert any(t["related_id"] == txn_id for t in past_to_now.json())

    before_today = api.get("/transactions", params={"date_to": "2020-01-01"}, headers=auth_headers)
    assert not any(t["related_id"] == txn_id for t in before_today.json())


def test_combined_status_and_gateway_filters(api: TestClient, auth_headers: dict) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": 8000}, headers=auth_headers)
    txn_id = deposit.json()["transaction"]["id"]

    matches = api.get("/transactions", params={"status": "pending", "gateway": "mock"}, headers=auth_headers)
    assert matches.status_code == 200
    assert any(t["related_id"] == txn_id for t in matches.json())

    no_matches = api.get("/transactions", params={"status": "success", "gateway": "mock"}, headers=auth_headers)
    assert not any(t["related_id"] == txn_id for t in no_matches.json())


def test_withdrawals_do_not_appear_in_payment_transactions(api: TestClient, auth_headers: dict) -> None:
    deposit = api.post("/wallet/deposit", json={"amount": 100000}, headers=auth_headers)
    api.post(
        f"/wallet/transactions/{deposit.json()['transaction']['id']}/mock-callback",
        json={"status": "success"},
        headers=auth_headers,
    )
    withdraw = api.post("/wallet/withdraw", json={"amount": 5000}, headers=auth_headers)
    withdraw_txn_id = withdraw.json()["transaction"]["id"]

    listed = api.get("/transactions", headers=auth_headers)
    assert not any(t["related_id"] == withdraw_txn_id for t in listed.json())


def test_cannot_see_another_users_transactions(api: TestClient, auth_headers: dict, auth_headers_b: dict) -> None:
    api.post("/wallet/deposit", json={"amount": 9000}, headers=auth_headers)

    b_listing = api.get("/transactions", headers=auth_headers_b)
    assert b_listing.status_code == 200
    assert b_listing.json() == []


def test_transactions_requires_authentication(api: TestClient) -> None:
    r = api.get("/transactions")
    assert r.status_code == 401
