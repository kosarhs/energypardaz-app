import uuid
from decimal import Decimal
from sqlalchemy import Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class ReferenceCustomer(Base):
    __tablename__ = "reference_customers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subscription_id: Mapped[str] = mapped_column(String(13), nullable=False, index=True)
    customer_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contractual_power: Mapped[Decimal | None] = mapped_column(Numeric(14, 3), nullable=True)
    tariff: Mapped[str | None] = mapped_column(String(255), nullable=True)
    grid_owner: Mapped[str | None] = mapped_column(String(255), nullable=True)
