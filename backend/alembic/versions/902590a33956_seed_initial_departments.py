"""seed initial departments

A few starter departments so `PATCH /tickets/{id}/assign` has real
department IDs to route to right away. Full admin CRUD for departments
(create/edit, assign agents - spec §7 "GET/POST/PATCH /admin/departments")
isn't built yet - these can be renamed/added to later via that endpoint
with no code change required.

Revision ID: 902590a33956
Revises: 5b6ecbbea95d
Create Date: 2026-07-16 18:21:20.248570

"""
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '902590a33956'
down_revision: Union[str, None] = '5b6ecbbea95d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

departments_table = sa.table(
    "departments",
    sa.column("id", sa.UUID()),
    sa.column("name", sa.String),
)

SEED_DEPARTMENTS = ["Billing & Payments", "Technical Support", "General Inquiries"]


def upgrade() -> None:
    op.bulk_insert(
        departments_table,
        [{"id": uuid.uuid4(), "name": name} for name in SEED_DEPARTMENTS],
    )


def downgrade() -> None:
    names = ", ".join(f"'{name}'" for name in SEED_DEPARTMENTS)
    op.execute(f"DELETE FROM departments WHERE name IN ({names})")
