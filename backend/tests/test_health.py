"""
Smoke test for the /health endpoint.

This checks nothing about business logic - it only confirms the FastAPI app
boots and responds, which is useful as a first automated check that the
scaffold itself is wired up correctly.
"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
