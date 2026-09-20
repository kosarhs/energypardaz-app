"""fix green and uninterruptible pricing value key"""

from alembic import op


revision = "15e8f9a0b1c2"
down_revision = "14d7e8f9a0b1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        UPDATE pricing_config
        SET value = jsonb_set(
            value - 'credit_rate',
            '{rate}',
            value->'credit_rate'
        )
        WHERE key IN ('rate_green', 'rate_uninterruptible')
          AND value ? 'credit_rate'
          AND NOT (value ? 'rate')
    """)


def downgrade() -> None:
    op.execute("""
        UPDATE pricing_config
        SET value = jsonb_set(
            value - 'rate',
            '{credit_rate}',
            value->'rate'
        )
        WHERE key IN ('rate_green', 'rate_uninterruptible')
          AND value ? 'rate'
    """)
