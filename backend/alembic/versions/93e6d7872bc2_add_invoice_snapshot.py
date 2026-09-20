"""add invoice snapshot

Revision ID: 93e6d7872bc2
Revises: 15e8f9a0b1c2
Create Date: 2026-09-15 13:13:46.790020

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '93e6d7872bc2'
down_revision: Union[str, None] = '15e8f9a0b1c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("invoices", sa.Column("snapshot", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("invoices", "snapshot")
