"""add credit request approval statuses

Revision ID: 511e7bc36335
Revises: f6089115c46c
Create Date: 2026-09-13 12:03:31.410350

"""
from typing import Sequence, Union

from alembic import op


revision: str = '511e7bc36335'
down_revision: Union[str, None] = 'f6089115c46c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE credit_request_status ADD VALUE IF NOT EXISTS 'approved'")
    op.execute("ALTER TYPE credit_request_status ADD VALUE IF NOT EXISTS 'rejected'")


def downgrade() -> None:
    pass