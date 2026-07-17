"""
One-off dev script: creates/promotes the RBAC test accounts used to
manually verify the customer/staff split (spec §10). NOT part of the app
itself - a helper to run once against the local dev stack, mirroring
exactly what `tests/conftest.py` does for the same purpose in automated
tests (direct DB writes, since there's no real "create a staff user"
endpoint - staff accounts are always promoted from a regular signup via
`PATCH /admin/users/{id}`, which is what this script simulates).

    docker compose exec backend python scripts/seed_staff_accounts.py

Produces four accounts total, covering every RBAC role needed for manual
QA (see the top-level task's verification checklist):
  - testuser1     / SuperSecret123   (customer   - already existed)
  - adminuser1    / AdminSecret123   (super_admin - already existed)
  - supportagent1 / AgentSecret123   (support_agent, scoped to a department)
  - deptadmin1    / DeptSecret123    (dept_admin, scoped to the SAME department)
"""

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.modules.departments.models import Department
from app.modules.users.models import User, UserRole

DEPARTMENT_NAME = "Billing & Payments"

# (phone, username, password, role)
ACCOUNTS = [
    ("+989120000002", "supportagent1", "AgentSecret123", UserRole.support_agent),
    ("+989120000003", "deptadmin1", "DeptSecret123", UserRole.dept_admin),
]


def main() -> None:
    db = SessionLocal()
    try:
        department = db.query(Department).filter(Department.name == DEPARTMENT_NAME).one_or_none()
        if department is None:
            department = db.query(Department).first()
        if department is None:
            raise SystemExit("No departments exist yet - run migrations/seed data first.")

        for phone, username, password, role in ACCOUNTS:
            user = db.query(User).filter(User.phone_number == phone).one_or_none()
            if user is None:
                user = User(phone_number=phone)
                db.add(user)

            user.username = username
            user.password_hash = hash_password(password)
            user.role = role
            user.department_id = department.id
            user.is_active = True
            user.full_name = username
            db.flush()
            print(f"{username} ({phone}) -> role={user.role.value} department_id={user.department_id}")

        db.commit()
        print(f"\nDepartment used for scoping: {department.name} ({department.id})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
