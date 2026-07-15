"""
Shared SQLAlchemy declarative base.

Every future SQLAlchemy model (users, bills, orders, ...) will inherit from
`Base` so that Alembic can discover all of them from one place when
generating migrations. No models exist yet — they will be added module by
module in later steps.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
