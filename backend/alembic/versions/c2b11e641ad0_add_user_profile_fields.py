"""add user profile fields

Revision ID: c2b11e641ad0
Revises: b7c91e4a2d11
Create Date: 2026-10-05 12:44:55.585853

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c2b11e641ad0"
down_revision: Union[str, None] = "b7c91e4a2d11"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("landline", sa.String(length=30), nullable=True))
    op.add_column("users", sa.Column("address", sa.String(length=500), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "profile_completed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "profile_completed")
    op.drop_column("users", "address")
    op.drop_column("users", "landline")
    op.drop_column("users", "email")