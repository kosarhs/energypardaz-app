"""
Shared ticket status-transition logic, used by both the regular
`PATCH /tickets/{id}/status` + `/assign` (tickets/router.py) and the
admin-wide `PATCH /admin/tickets/{id}` (admin/router.py) - kept in one
place so `closed_at` bookkeeping and the "notify on status change"
behavior (spec §8) can't drift between call sites.
"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.modules.notifications.models import NotificationChannel
from app.modules.notifications.service import send_notification
from app.modules.tickets.models import Ticket, TicketStatus
from app.modules.users.models import User


def apply_status_transition(ticket: Ticket, new_status: TicketStatus) -> Ticket:
    """
    Sets `ticket.status` and keeps `closed_at` consistent with it:
    stamped the moment a ticket first becomes `closed`, cleared again if
    it's ever reopened (moved to any non-closed status).
    """
    if new_status == TicketStatus.closed and ticket.status != TicketStatus.closed:
        ticket.closed_at = datetime.now(timezone.utc)
    elif new_status != TicketStatus.closed and ticket.status == TicketStatus.closed:
        ticket.closed_at = None

    ticket.status = new_status
    return ticket


def notify_ticket_status_change_if_changed(db: Session, ticket: Ticket, old_status: TicketStatus) -> None:
    """
    Spec §8: "Notification on status change or new reply" (the "new
    reply" half isn't wired up - only status changes, per this feature's
    explicit scope). Call this AFTER `db.commit()`, once `ticket.status`
    reflects its final value. Only fires if status is actually different
    from `old_status`, so a no-op update (e.g. `/assign` on a ticket
    that's already `assigned`) doesn't send a duplicate notification.
    """
    if ticket.status == old_status:
        return
    owner = db.get(User, ticket.user_id)
    if owner is None:  # pragma: no cover - a ticket always has an owning user
        return
    send_notification(
        db,
        user=owner,
        channel=NotificationChannel.sms,
        template_key="ticket_status_changed",
        message=f"Your support ticket '{ticket.subject}' status changed to '{ticket.status.value}'.",
        payload={"ticket_id": str(ticket.id), "old_status": old_status.value, "new_status": ticket.status.value},
    )
