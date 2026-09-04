"""
Ticket endpoints - spec §7 ("Tickets") and §8 ("Support Tickets").

Visibility rules (per spec §10 roles table):
- A `customer` (or any other non-staff role) can only ever see/reply to
  their OWN tickets - `GET /tickets` never lists other users' tickets, and
  `GET /tickets/{id}` / `POST /tickets/{id}/messages` return a plain 404
  for tickets they don't own (never 403, so a caller can't use the
  response to probe which ticket IDs exist).
- `support_agent` / `dept_admin` / `super_admin` ("staff") can view and
  reply to ANY ticket - they're expected to work tickets that aren't
  theirs. There's no per-agent "assigned to me" filter yet since the spec
  doesn't define an assigned-agent column, only `department_id`.
- Department routing (`PATCH /tickets/{id}/assign`) and status changes
  (`PATCH /tickets/{id}/status`) are admin-only per spec §8 ("Department
  routing is admin-only") - restricted to `dept_admin`/`super_admin`, not
  `support_agent` (spec §10: agents "view/respond", only dept_admin
  "manage[s] tickets + agents").

A full "GET /tickets" for admins to see ALL tickets across all users is a
separate, not-yet-built endpoint (`GET/PATCH /admin/tickets`, spec §7
"Admin") - this module only implements the regular end-user surface.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_role
from app.db.session import get_db
from app.modules.departments.models import Department
from app.modules.tickets.models import Ticket, TicketMessage, TicketMessageSenderType, TicketStatus
from app.modules.tickets.schemas import (
    TicketAssignIn,
    TicketCreateIn,
    TicketDetailOut,
    TicketMessageCreateIn,
    TicketMessageOut,
    TicketOut,
    TicketStatusIn,
)
from app.modules.tickets.service import apply_status_transition, notify_ticket_status_change_if_changed
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/tickets", tags=["tickets"])

STAFF_ROLES = (UserRole.support_agent, UserRole.dept_admin, UserRole.super_admin)
TICKET_ADMIN_ROLES = (UserRole.dept_admin, UserRole.super_admin)


def _get_visible_ticket_or_404(db: Session, ticket_id: uuid.UUID, current_user: User) -> Ticket:
    ticket = db.scalar(select(Ticket).where(Ticket.id == ticket_id))
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.user_id != current_user.id and current_user.role not in STAFF_ROLES:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    return ticket


def _get_any_ticket_or_404(db: Session, ticket_id: uuid.UUID) -> Ticket:
    """For the admin-only status/assign endpoints - no ownership scoping, just existence."""
    ticket = db.scalar(select(Ticket).where(Ticket.id == ticket_id))
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    return ticket


@router.post("", response_model=TicketDetailOut, status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Ticket:
    ticket = Ticket(
        user_id=current_user.id,
        category=payload.category,
        priority=payload.priority,
        status=TicketStatus.open,
        subject=payload.subject,
    )
    db.add(ticket)
    db.flush()  # need ticket.id for the opening message below

    opening_message = TicketMessage(
        ticket_id=ticket.id,
        sender_type=TicketMessageSenderType.user,
        message=payload.message,
        attachment_url=payload.attachment_url,
    )
    db.add(opening_message)
    db.commit()
    db.refresh(ticket)

    return _to_detail(ticket, [opening_message], _user_display_name(current_user))


@router.get("", response_model=list[TicketOut])
def list_my_tickets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Ticket]:
    return list(
        db.scalars(select(Ticket).where(Ticket.user_id == current_user.id).order_by(Ticket.created_at.desc()))
    )


@router.get("/{ticket_id}", response_model=TicketDetailOut)
def get_ticket(
    ticket_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetailOut:
    ticket = _get_visible_ticket_or_404(db, ticket_id, current_user)
    messages = list(
        db.scalars(select(TicketMessage).where(TicketMessage.ticket_id == ticket.id).order_by(TicketMessage.created_at))
    )
    owner = db.get(User, ticket.user_id)
    display_name = _user_display_name(owner) if owner else ticket.user_id.hex
    return _to_detail(ticket, messages, display_name)


@router.post("/{ticket_id}/messages", response_model=TicketMessageOut, status_code=status.HTTP_201_CREATED)
def add_ticket_message(
    ticket_id: uuid.UUID,
    payload: TicketMessageCreateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketMessage:
    ticket = _get_visible_ticket_or_404(db, ticket_id, current_user)

    sender_type = TicketMessageSenderType.agent if current_user.role in STAFF_ROLES else TicketMessageSenderType.user

    message = TicketMessage(
        ticket_id=ticket.id,
        sender_type=sender_type,
        message=payload.message,
        attachment_url=payload.attachment_url,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def _require_department_scope(current_user: User, ticket: Ticket, target_department_id: uuid.UUID | None = None) -> None:
    """Same department-scoping rule as `admin/router.py`'s `_require_ticket_department_access` - kept in sync since both endpoints touch the same `tickets` table under the same spec §10 rule."""
    if current_user.role == UserRole.super_admin:
        return
    if current_user.department_id is None or ticket.department_id not in (None, current_user.department_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only access tickets in your own department.")
    if target_department_id is not None and target_department_id != current_user.department_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only assign tickets to your own department.")


@router.patch("/{ticket_id}/status", response_model=TicketOut)
def update_ticket_status(
    ticket_id: uuid.UUID,
    payload: TicketStatusIn,
    current_admin: User = Depends(require_role(*TICKET_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> Ticket:
    ticket = _get_any_ticket_or_404(db, ticket_id)
    _require_department_scope(current_admin, ticket)

    old_status = ticket.status
    apply_status_transition(ticket, payload.status)
    db.commit()
    db.refresh(ticket)

    notify_ticket_status_change_if_changed(db, ticket, old_status)
    return ticket


@router.patch("/{ticket_id}/assign", response_model=TicketOut)
def assign_ticket_department(
    ticket_id: uuid.UUID,
    payload: TicketAssignIn,
    current_admin: User = Depends(require_role(*TICKET_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> Ticket:
    ticket = _get_any_ticket_or_404(db, ticket_id)
    _require_department_scope(current_admin, ticket)

    if ticket.status == TicketStatus.closed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot reassign a closed ticket.")

    _require_department_scope(current_admin, ticket, target_department_id=payload.department_id)

    department = db.get(Department, payload.department_id)
    if department is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")

    old_status = ticket.status
    ticket.department_id = department.id
    apply_status_transition(ticket, TicketStatus.assigned)
    db.commit()
    db.refresh(ticket)

    notify_ticket_status_change_if_changed(db, ticket, old_status)
    return ticket


def _user_display_name(user: User) -> str:
    """Customer display name for the conversation view — full_name → username → phone."""
    return user.full_name or user.username or user.phone_number


def _to_detail(ticket: Ticket, messages: list[TicketMessage], user_display_name: str) -> TicketDetailOut:
    return TicketDetailOut(
        id=ticket.id,
        department_id=ticket.department_id,
        category=ticket.category,
        priority=ticket.priority,
        status=ticket.status,
        subject=ticket.subject,
        sla_due_at=ticket.sla_due_at,
        closed_at=ticket.closed_at,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        user_display_name=user_display_name,
        messages=[TicketMessageOut.model_validate(m) for m in messages],
    )
