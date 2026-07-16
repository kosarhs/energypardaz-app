"""
SQLAlchemy models for the `tickets` and `ticket_messages` tables - spec §6.

A ticket's opening complaint/question is stored as the *first*
`ticket_messages` row (`sender_type=user`), not as a column on `tickets`
itself - that's why `attachment_url` lives on the message, not the ticket
(matches the spec's column layout exactly: attachments are a
`ticket_messages` concern). `POST /tickets` therefore creates both rows
together in one call - see router.py.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class TicketPriority(str, enum.Enum):
    normal = "normal"
    urgent = "urgent"


class TicketStatus(str, enum.Enum):
    open = "open"
    in_review = "in_review"
    assigned = "assigned"
    closed = "closed"


class TicketMessageSenderType(str, enum.Enum):
    user = "user"
    agent = "agent"


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    # Only ever set by an admin via PATCH /tickets/{id}/assign - a customer
    # never picks their own department (spec §8: "Department routing is
    # admin-only").
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id"), nullable=True
    )

    category: Mapped[str] = mapped_column(String(100), nullable=False)
    priority: Mapped[TicketPriority] = mapped_column(
        SAEnum(TicketPriority, name="ticket_priority", native_enum=True),
        nullable=False,
        default=TicketPriority.normal,
    )
    status: Mapped[TicketStatus] = mapped_column(
        SAEnum(TicketStatus, name="ticket_status", native_enum=True),
        nullable=False,
        default=TicketStatus.open,
        index=True,
    )
    subject: Mapped[str] = mapped_column(String(200), nullable=False)

    # Not in the spec's literal §6 column list - added so the admin
    # module's "set priority/SLA" and "support performance report"
    # behavior notes (§8) have something real to work with. `sla_due_at`
    # is only ever set by an admin (PATCH /admin/tickets/{id}); `closed_at`
    # is set/cleared automatically whenever `status` transitions to/away
    # from `closed` - see tickets/service.py `apply_status_transition`.
    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class TicketMessage(Base):
    __tablename__ = "ticket_messages"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tickets.id"), nullable=False, index=True
    )
    sender_type: Mapped[TicketMessageSenderType] = mapped_column(
        SAEnum(TicketMessageSenderType, name="ticket_message_sender_type", native_enum=True), nullable=False
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    attachment_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
