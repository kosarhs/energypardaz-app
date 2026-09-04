"""Request/response shapes for the `tickets` module - spec §7 ("Tickets")."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.tickets.models import TicketMessageSenderType, TicketPriority, TicketStatus


class TicketMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sender_type: TicketMessageSenderType
    message: str
    attachment_url: str | None
    created_at: datetime


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    department_id: UUID | None
    category: str
    priority: TicketPriority
    status: TicketStatus
    subject: str
    sla_due_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TicketDetailOut(TicketOut):
    # Display name of the ticket owner (the customer who opened this ticket).
    # Built from full_name → username → phone_number, whichever is first
    # non-empty. Safe to include: customers already know their own name; staff
    # legitimately need it to label customer messages in the conversation view.
    # Agent identities are deliberately NOT included here - customers never
    # see a real agent name, only "کارشناس پشتیبانی".
    user_display_name: str
    messages: list[TicketMessageOut]


class TicketCreateIn(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    priority: TicketPriority = TicketPriority.normal
    # The opening complaint/question - becomes the first ticket_messages row.
    message: str = Field(min_length=1)
    attachment_url: str | None = None

    @field_validator("subject", "category", "message")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("must not be blank")
        return v


class TicketMessageCreateIn(BaseModel):
    message: str = Field(min_length=1)
    attachment_url: str | None = None

    @field_validator("message")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("must not be blank")
        return v


class TicketStatusIn(BaseModel):
    status: TicketStatus


class TicketAssignIn(BaseModel):
    department_id: UUID
