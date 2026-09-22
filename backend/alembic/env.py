"""
Alembic migration environment.

This wires Alembic up to our SQLAlchemy `Base` (so `--autogenerate` can see
future models) and reads the real database URL from the app settings /
environment variable, instead of hardcoding it in alembic.ini.

No models are imported yet because no models exist yet - each module will
import its own models here once they're built, so `alembic revision
--autogenerate` can detect them.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import settings
from app.db.base import Base

# Import every module's models here so Alembic's `--autogenerate` can see
# them (they register themselves on `Base.metadata` just by being imported).
from app.modules.admin.models import AuditLog  # noqa: F401
from app.modules.bills.models import Bill  # noqa: F401
from app.modules.bills.reference_models import ReferenceCustomer  # noqa: F401
from app.modules.invoices.models import Invoice  # noqa: F401
from app.modules.departments.models import Department  # noqa: F401
from app.modules.notifications.models import Notification  # noqa: F401
from app.modules.purchase.models import CreditRequest, Order, PricingConfig  # noqa: F401
from app.modules.tickets.models import Ticket, TicketMessage  # noqa: F401
from app.modules.transactions.models import PaymentTransaction  # noqa: F401
from app.modules.users.models import User  # noqa: F401
from app.modules.wallet.models import Wallet, WalletTransaction  # noqa: F401

# Alembic Config object, giving access to values within alembic.ini
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Override the placeholder URL from alembic.ini with the real one from
# our environment-based settings.
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)

# Target metadata for 'autogenerate' support. Empty until modules add
# their models by importing them above and letting them register on Base.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations without a live DB connection (generates SQL only)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live DB connection."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

