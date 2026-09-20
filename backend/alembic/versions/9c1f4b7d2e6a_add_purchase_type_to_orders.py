"""add purchase_type to orders

Revision ID: 9c1f4b7d2e6a
Revises: 87e5aa7c4c83
Create Date: 2026-09-08
"""

from alembic import op
import sqlalchemy as sa


revision = "9c1f4b7d2e6a"
down_revision = "87e5aa7c4c83"
branch_labels = None
depends_on = None


def upgrade() -> None:
    purchase_type_enum = sa.Enum("cash", "credit", name="purchase_type")
    purchase_type_enum.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "orders",
        sa.Column(
            "purchase_type",
            purchase_type_enum,
            nullable=True,
        ),
    )

    op.execute("UPDATE orders SET purchase_type = 'cash' WHERE purchase_type IS NULL")

    op.alter_column(
        "orders",
        "purchase_type",
        existing_type=purchase_type_enum,
        nullable=False,
        server_default="cash",
    )


def downgrade() -> None:
    op.drop_column("orders", "purchase_type")
    sa.Enum(name="purchase_type").drop(op.get_bind(), checkfirst=True)