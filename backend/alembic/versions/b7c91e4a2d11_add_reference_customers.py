"""add reference customers table

Revision ID: b7c91e4a2d11
Revises: ae96bbb7ab9c
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b7c91e4a2d11"
down_revision = "93e6d7872bc2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "reference_customers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subscription_id", sa.String(length=13), nullable=False),
        sa.Column("customer_name", sa.String(length=255), nullable=True),
        sa.Column("contractual_power", sa.Numeric(14, 3), nullable=True),
        sa.Column("tariff", sa.String(length=255), nullable=True),
        sa.Column("grid_owner", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_reference_customers_subscription_id",
        "reference_customers",
        ["subscription_id"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        "ix_reference_customers_subscription_id",
        table_name="reference_customers",
    )
    op.drop_table("reference_customers")
