"""add green and uninterruptible pricing config

Revision ID: 13c9b2d4e5f6
Revises: 12c8a7836eae
"""

from uuid import uuid4

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "13c9b2d4e5f6"
down_revision = "12c8a7836eae"
branch_labels = None
depends_on = None


pricing_config_table = sa.table(
    "pricing_config",
    sa.column("id", sa.UUID()),
    sa.column("key", sa.String),
    sa.column("value", JSONB),
)


SEED_RATES = [
    {"key": "rate_green", "rate": 8000},
    {"key": "rate_uninterruptible", "rate": 700},
]


def upgrade() -> None:
    op.bulk_insert(
        pricing_config_table,
        [
            {
                "id": uuid4(),
                "key": row["key"],
                "value": {"rate": row["rate"], "unit": "toman_per_kwh"},
            }
            for row in SEED_RATES
        ],
    )


def downgrade() -> None:
    keys = ", ".join(f"'{row['key']}'" for row in SEED_RATES)
    op.execute(f"DELETE FROM pricing_config WHERE key IN ({keys})")
