"""
Load test for the Electricity Platform API - see docs/LOAD_TESTING.md for
the full plain-language "how to run this and read the results" guide.

Simulates a realistic customer session: log in ONCE (like a real person
opening the app), then repeatedly check the dashboard, price a purchase,
and check the wallet balance, with a short random pause between actions
(like a real person reading the screen) instead of hammering the API as
fast as physically possible.

Requires 50 pre-created test accounts (loadtest001..loadtest050) - see
backend/scripts/seed_load_test_users.py. Using 50 DIFFERENT accounts (not
the same one 50 times) matters here: the API's login endpoint is
rate-limited per account (see docs/LOAD_TESTING.md's important note about
also raising the PER-IP login limit before running this).
"""

import itertools
import random
import threading

from locust import HttpUser, between, task
from locust.exception import StopUser

NUM_TEST_USERS = 50
TEST_PASSWORD = "LoadTest123!"

# Hands out one test account per simulated Locust user (thread-safe, so
# users starting at the exact same instant during ramp-up never get
# double-assigned the same account) - cycles back to loadtest001 if more
# than 50 simulated users are ever started in one run.
_user_pool = itertools.cycle([f"loadtest{i:03d}" for i in range(1, NUM_TEST_USERS + 1)])
_user_pool_lock = threading.Lock()


def _claim_username() -> str:
    with _user_pool_lock:
        return next(_user_pool)


class CustomerSession(HttpUser):
    """One simulated customer, from login to browsing."""

    # A real person pauses between clicks - without this, Locust would
    # fire requests back-to-back as fast as the network allows, which
    # tests something closer to "how fast can this server refuse traffic"
    # than "what does normal usage feel like under load".
    wait_time = between(1, 3)

    def on_start(self) -> None:
        """Runs exactly once when this simulated user starts (not on every
        loop) - exactly like a real person logging in once per visit."""
        username = _claim_username()
        response = self.client.post(
            "/auth/login",
            json={"username": username, "password": TEST_PASSWORD},
            name="/auth/login",
        )
        if response.status_code != 200:
            # A failed login means every other request below would just
            # fail too (no token) - stop THIS one simulated user cleanly
            # (StopUser) rather than letting confusing 401s pile up, and
            # rather than killing the whole test run over one bad login.
            response.failure(f"Login failed for {username}: {response.status_code} {response.text}")
            raise StopUser()

        token = response.json()["access_token"]
        self.client.headers.update({"Authorization": f"Bearer {token}"})

    @task(3)
    def view_dashboard(self) -> None:
        self.client.get("/dashboard/summary", name="/dashboard/summary")

    @task(2)
    def get_purchase_quote(self) -> None:
        payload = {
            "off_peak_kwh": random.choice([5, 10, 20, 50]),
            "mid_peak_kwh": random.choice([0, 5, 10]),
            "peak_kwh": random.choice([0, 2, 5]),
        }
        self.client.post("/purchase/quote", json=payload, name="/purchase/quote")

    @task(2)
    def view_wallet(self) -> None:
        self.client.get("/wallet", name="/wallet")
