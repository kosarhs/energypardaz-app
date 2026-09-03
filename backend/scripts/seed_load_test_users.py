"""
One-off dev/staging script: creates 50 throwaway customer accounts used
ONLY by the Locust load test (see loadtest/locustfile.py and
docs/LOAD_TESTING.md). Mirrors the same direct-DB-write pattern as
scripts/seed_staff_accounts.py, for the same reason: creating 50 real
accounts through the normal OTP flow would mean sending 50 real SMS
messages, which is unnecessary just to load-test the API.

    docker compose exec backend python -m scripts.seed_load_test_users

Produces accounts loadtest001 .. loadtest050, all with the password
"LoadTest123!", phone numbers +98919000001.. +98919000050 (a clearly fake,
sequential range that will never collide with a real customer's number).

⚠️ Local/staging use only - never run this against a production database.
These are dummy accounts with a shared, publicly-visible-in-this-repo
password; they must never exist anywhere real customers can reach them.
"""

from app.core.security import hash_password
from app.db.session import SessionLocal

# Unused directly, but required: `User.department_id` has a foreign key to
# `departments.id`, and SQLAlchemy can't resolve that FK when flushing
# unless this module has been imported somewhere first (mirrors the same
# import in scripts/seed_staff_accounts.py) - without it, `db.flush()`
# below fails with `NoReferencedTableError: ... could not find table
# 'departments'`.
from app.modules.departments.models import Department  # noqa: F401
from app.modules.users.models import User, UserRole

NUM_USERS = 50
PASSWORD = "LoadTest123!"


def main() -> None:
    db = SessionLocal()
    try:
        for i in range(1, NUM_USERS + 1):
            username = f"loadtest{i:03d}"
            phone = f"+98919000{i:03d}"

            user = db.query(User).filter(User.username == username).one_or_none()
            if user is None:
                user = User(phone_number=phone)
                db.add(user)

            user.username = username
            user.password_hash = hash_password(PASSWORD)
            user.role = UserRole.customer
            user.is_active = True
            user.full_name = f"Load Test User {i:03d}"
            db.flush()

        db.commit()
        print(f"Created/updated {NUM_USERS} load-test accounts: loadtest001..loadtest{NUM_USERS:03d}, password: {PASSWORD}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
