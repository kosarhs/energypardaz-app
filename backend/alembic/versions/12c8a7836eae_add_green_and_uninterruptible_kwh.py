"""add green and uninterruptible kwh

Revision ID: 12c8a7836eae
Revises: 511e7bc36335
Create Date: 2026-09-14 19:33:20.401826

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '12c8a7836eae'
down_revision: Union[str, None] = '511e7bc36335'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("green_kwh", sa.Numeric(18, 3), nullable=False, server_default="0"))
    op.add_column("orders", sa.Column("uninterruptible_kwh", sa.Numeric(18, 3), nullable=False, server_default="0"))
    op.add_column("credit_requests", sa.Column("green_kwh", sa.Numeric(18, 3), nullable=False, server_default="0"))
    op.add_column("credit_requests", sa.Column("uninterruptible_kwh", sa.Numeric(18, 3), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("credit_requests", "uninterruptible_kwh")
    op.drop_column("credit_requests", "green_kwh")
    op.drop_column("orders", "uninterruptible_kwh")
    op.drop_column("orders", "green_kwh")