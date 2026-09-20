"""fix new pricing value key

Revision ID: 14d7e8f9a0b1
Revises: 13c9b2d4e5f6
"""

from alembic import op


revision = "14d7e8f9a0b1"
down_revision = "13c9b2d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        UPDATE pricing_config
        SET value = jsonb_set(value - 'rate', '{credit_rate}', value->'rate')
        WHERE key IN ('rate_green', 'rate_uninterruptible')
    """)


def downgrade() -> None:
    op.execute("""
        UPDATE pricing_config
        SET value = jsonb_set(value - 'credit_rate', '{rate}', value->'credit_rate')
        WHERE key IN ('rate_green', 'rate_uninterruptible')
    """)
