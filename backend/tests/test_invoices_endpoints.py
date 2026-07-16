"""Endpoint tests for the `invoices` module - spec §7 ("Invoices")."""

from fastapi.testclient import TestClient


def test_proforma_from_order_uses_the_orders_exact_price(api: TestClient, auth_headers: dict) -> None:
    order = api.post(
        "/purchase/orders",
        json={
            "off_peak_kwh": 10,
            "mid_peak_kwh": 10,
            "peak_kwh": 10,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
        headers=auth_headers,
    ).json()

    proforma = api.post("/invoices/proforma", json={"order_id": order["id"]}, headers=auth_headers)
    assert proforma.status_code == 201
    body = proforma.json()
    assert body["amount"] == "13500.00"
    assert body["type"] == "proforma"
    assert body["status"] == "open"
    assert body["number"].startswith("PF-")
    assert body["valid_until"] is not None


def test_proforma_with_manual_amount_and_missing_source_rejected(api: TestClient, auth_headers: dict) -> None:
    manual = api.post("/invoices/proforma", json={"amount": 25000}, headers=auth_headers)
    assert manual.status_code == 201
    assert manual.json()["amount"] == "25000.00"
    assert manual.json()["order_id"] is None

    missing = api.post("/invoices/proforma", json={}, headers=auth_headers)
    assert missing.status_code == 422


def test_list_invoices_and_filter_by_status(api: TestClient, auth_headers: dict) -> None:
    api.post("/invoices/proforma", json={"amount": 1000}, headers=auth_headers)
    api.post("/invoices/proforma", json={"amount": 2000}, headers=auth_headers)

    listed = api.get("/invoices", headers=auth_headers)
    assert listed.status_code == 200
    assert len(listed.json()) >= 2

    open_only = api.get("/invoices?status=open", headers=auth_headers)
    assert all(inv["status"] == "open" for inv in open_only.json())

    closed_only = api.get("/invoices?status=closed", headers=auth_headers)
    assert closed_only.json() == []


def test_pdf_download_returns_valid_pdf_and_is_owner_only(
    api: TestClient, auth_headers: dict, auth_headers_b: dict
) -> None:
    invoice = api.post("/invoices/proforma", json={"amount": 5000}, headers=auth_headers).json()

    pdf = api.get(f"/invoices/{invoice['id']}/pdf", headers=auth_headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content[:4] == b"%PDF"
    assert len(pdf.content) > 100

    forbidden = api.get(f"/invoices/{invoice['id']}/pdf", headers=auth_headers_b)
    assert forbidden.status_code == 404
