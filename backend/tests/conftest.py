"""
Shared fixtures for endpoint-level tests.

These tests exercise the real FastAPI app through `TestClient`, which talks
to the same (dev) Postgres/Redis that `docker compose up` already runs -
this is the same stack the app uses normally, not a separate test
database. Each test creates its own throwaway user with a random phone
number, so tests don't collide with each other or with real accounts.
"""

import random
import re

import pytest
from fastapi.testclient import TestClient

import app.modules.auth.router as auth_router_module
import app.modules.notifications.service as notifications_service_module
from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.redis_client import redis_client
from app.db.session import SessionLocal
from app.main import app
from app.modules.departments.models import Department
from app.modules.users.models import User, UserRole

client = TestClient(app)

# There's no real Celery worker running against this test process - every
# `.delay(...)` call (campaign sending, spec §8 "Admin broadcasts") must
# run synchronously, in-process, right when it's called, or tests that
# assert on its effect (a fanned-out `notifications` row) would see
# nothing yet. `task_eager_propagates` means a task raising still raises
# in the calling test, instead of silently swallowing it.
celery_app.conf.update(task_always_eager=True, task_eager_propagates=True)

_CODE_RE = re.compile(r"(\d{5})")


class CapturingSmsProvider:
    """Stands in for MockSmsProvider so tests can read the OTP code that was 'sent' without scraping logs."""

    def __init__(self) -> None:
        self.messages: list[tuple[str, str]] = []

    def send_sms(self, phone_number: str, message: str) -> None:
        self.messages.append((phone_number, message))

    def last_code(self) -> str:
        assert self.messages, "No SMS was sent."
        match = _CODE_RE.search(self.messages[-1][1])
        assert match, f"No OTP code found in last SMS: {self.messages[-1][1]}"
        return match.group(1)


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """
    Every OTP/login endpoint is rate-limited per spec §8. Without this,
    running many tests back-to-back (each one logging in a fresh user)
    would eventually trip the per-IP limiter, since TestClient always uses
    the same source IP. Resetting before each test isolates test-to-test
    interference from the rate limiter's *own* behavior, which gets its
    own dedicated test instead.
    """
    for key in redis_client.scan_iter(match="ratelimit:*"):
        redis_client.delete(key)
    yield


@pytest.fixture(autouse=True)
def _default_payment_gateway_is_mock(monkeypatch: pytest.MonkeyPatch):
    """
    The real `.env` now sets PAYMENT_GATEWAY=zarinpal for manual sandbox
    testing (see integrations/payment_gateway) - but the general test suite
    must stay deterministic and make zero real network calls by default.
    Dedicated Zarinpal tests override this explicitly (and mock the
    outgoing HTTP call themselves) - see test_payment_gateway_config.py and
    test_zarinpal_payment_gateway.py.
    """
    monkeypatch.setattr(settings, "PAYMENT_GATEWAY", "")
    yield


@pytest.fixture()
def api() -> TestClient:
    return client


@pytest.fixture()
def sms(monkeypatch) -> CapturingSmsProvider:
    provider = CapturingSmsProvider()
    # Two call sites need patching, not one: auth/router.py sends directly
    # for brand-new phone numbers (no user row yet to notify), while
    # everything else (existing-user OTPs, payment/ticket notifications)
    # goes through notifications/service.py's send_notification(). Both
    # must resolve to the SAME provider instance so `sms.last_code()`
    # always sees every message, regardless of which path sent it.
    monkeypatch.setattr(auth_router_module, "get_sms_provider", lambda: provider)
    monkeypatch.setattr(notifications_service_module, "get_sms_provider", lambda: provider)
    return provider


def random_phone() -> str:
    return "+989" + "".join(random.choices("0123456789", k=9))


def create_user_and_login(api: TestClient, sms: CapturingSmsProvider) -> dict:
    """Runs the real OTP request/verify flow for a brand-new random phone number and returns the tokens + phone."""
    phone = random_phone()
    r = api.post("/auth/otp/request", json={"phone_number": phone})
    assert r.status_code == 200, r.text

    code = sms.last_code()
    v = api.post("/auth/otp/verify", json={"phone_number": phone, "code": code})
    assert v.status_code == 200, v.text

    tokens = v.json()
    return {"phone": phone, "access_token": tokens["access_token"], "refresh_token": tokens["refresh_token"]}


@pytest.fixture()
def user_a(api: TestClient, sms: CapturingSmsProvider) -> dict:
    return create_user_and_login(api, sms)


@pytest.fixture()
def user_b(api: TestClient, sms: CapturingSmsProvider) -> dict:
    return create_user_and_login(api, sms)


@pytest.fixture()
def auth_headers(user_a: dict) -> dict:
    return {"Authorization": f"Bearer {user_a['access_token']}"}


@pytest.fixture()
def auth_headers_b(user_b: dict) -> dict:
    return {"Authorization": f"Bearer {user_b['access_token']}"}


def set_user_role(phone: str, role: UserRole) -> None:
    """
    Directly promotes a test user's role in the DB. There's no real
    endpoint for this yet (that's the not-yet-built `admin` module's
    `GET/PATCH /admin/users`), so tests that need a staff/admin user reach
    straight into the DB, exactly like a one-off manual promotion would.
    """
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.phone_number == phone).one()
        user.role = role
        db.commit()
    finally:
        db.close()


@pytest.fixture()
def dept_admin_headers(api: TestClient, sms: CapturingSmsProvider) -> dict:
    admin = create_user_and_login(api, sms)
    set_user_role(admin["phone"], UserRole.dept_admin)
    return {"Authorization": f"Bearer {admin['access_token']}"}


@pytest.fixture()
def support_agent_headers(api: TestClient, sms: CapturingSmsProvider) -> dict:
    agent = create_user_and_login(api, sms)
    set_user_role(agent["phone"], UserRole.support_agent)
    return {"Authorization": f"Bearer {agent['access_token']}"}


@pytest.fixture()
def super_admin(api: TestClient, sms: CapturingSmsProvider) -> dict:
    admin = create_user_and_login(api, sms)
    set_user_role(admin["phone"], UserRole.super_admin)
    return admin


@pytest.fixture()
def super_admin_headers(super_admin: dict) -> dict:
    return {"Authorization": f"Bearer {super_admin['access_token']}"}


def create_department(name: str | None = None) -> str:
    """Creates a department directly in the DB - same spirit as `set_user_role`: there's a real `POST /admin/departments` now, but it's `super_admin`-only, so tests that just need *a* department to scope a `dept_admin`/`support_agent` fixture to reach straight into the DB instead of spinning up a super_admin just for setup."""
    db = SessionLocal()
    try:
        department = Department(name=name or f"Test Dept {random_phone()[-8:]}")
        db.add(department)
        db.commit()
        db.refresh(department)
        return str(department.id)
    finally:
        db.close()


def set_user_department(phone: str, department_id: str | None) -> None:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.phone_number == phone).one()
        user.department_id = department_id
        db.commit()
    finally:
        db.close()


@pytest.fixture()
def department_a() -> str:
    """A dedicated (not one of the seeded/shared) department, so ticket-count assertions in RBAC-scoping tests aren't polluted by other tests' data."""
    return create_department()


@pytest.fixture()
def department_b() -> str:
    return create_department()


@pytest.fixture()
def dept_admin_with_department(api: TestClient, sms: CapturingSmsProvider, department_a: str) -> dict:
    """A `dept_admin` actually scoped to a department - spec §10's "within their department" only means something once one is assigned. Plain `dept_admin_headers` deliberately has `department_id=None` (tests general RBAC gating, not scoping)."""
    admin = create_user_and_login(api, sms)
    set_user_role(admin["phone"], UserRole.dept_admin)
    set_user_department(admin["phone"], department_a)
    return {**admin, "department_id": department_a}


@pytest.fixture()
def dept_admin_with_department_headers(dept_admin_with_department: dict) -> dict:
    return {"Authorization": f"Bearer {dept_admin_with_department['access_token']}"}


@pytest.fixture()
def support_agent_with_department(api: TestClient, sms: CapturingSmsProvider, department_a: str) -> dict:
    agent = create_user_and_login(api, sms)
    set_user_role(agent["phone"], UserRole.support_agent)
    set_user_department(agent["phone"], department_a)
    return {**agent, "department_id": department_a}


@pytest.fixture()
def support_agent_with_department_headers(support_agent_with_department: dict) -> dict:
    return {"Authorization": f"Bearer {support_agent_with_department['access_token']}"}
