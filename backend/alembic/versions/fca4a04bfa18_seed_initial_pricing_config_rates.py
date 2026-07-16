"""seed initial pricing_config rates

Initial time-of-use rates for the `purchase` module's pricing engine (spec
§4.5 - "pricing is data, not code"). These are seed values only - the
business owner can change them later via the admin pricing-config endpoint
(not built yet) with no code change required.

Revision ID: fca4a04bfa18
Revises: 0e8f8ff4af27
Create Date: 2026-07-16 14:47:26.035098

"""
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


# revision identifiers, used by Alembic.
revision: str = 'fca4a04bfa18'
down_revision: Union[str, None] = '0e8f8ff4af27'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

pricing_config_table = sa.table(
    "pricing_config",
    sa.column("id", sa.UUID()),
    sa.column("key", sa.String),
    sa.column("value", JSONB),
)

# Toman per kWh - see app/modules/purchase/pricing.py.
SEED_RATES = [
    {"key": "rate_off_peak", "rate": 300},
    {"key": "rate_mid_peak", "rate": 450},
    {"key": "rate_peak", "rate": 600},
]


def upgrade() -> None:
    op.bulk_insert(
        pricing_config_table,
        [
            {
                "id": uuid.uuid4(),
                "key": row["key"],
                "value": {"rate": row["rate"], "unit": "toman_per_kwh"},
            }
            for row in SEED_RATES
        ],
    )


def downgrade() -> None:
    keys = ", ".join(f"'{row['key']}'" for row in SEED_RATES)
    op.execute(f"DELETE FROM pricing_config WHERE key IN ({keys})")
