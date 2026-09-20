"""add initial credit rates to pricing config

Revision ID: 87e5aa7c4c83
Revises: d46a854b555d
Create Date: 2026-09-07 20:57:24.050240
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '87e5aa7c4c83'
down_revision: Union[str, None] = 'd46a854b555d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text("""
            UPDATE pricing_config
            SET value = value || jsonb_build_object(
                'credit_rate',
                CASE key
                    WHEN 'rate_off_peak' THEN 330
                    WHEN 'rate_mid_peak' THEN 495
                    WHEN 'rate_peak' THEN 660
                END
            )
            WHERE key IN ('rate_off_peak', 'rate_mid_peak', 'rate_peak')
              AND NOT (value ? 'credit_rate')
        """)
    )


def downgrade() -> None:
    op.execute(
        sa.text("""
            UPDATE pricing_config
            SET value = value - 'credit_rate'
            WHERE key IN ('rate_off_peak', 'rate_mid_peak', 'rate_peak')
        """)
    )
