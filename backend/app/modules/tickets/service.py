"""
Shared ticket status-transition logic, used by both the regular
`PATCH /tickets/{id}/status` (tickets/router.py) and the admin-wide
`PATCH /admin/tickets/{id}` (admin/router.py) - kept in one place so
`closed_at` bookkeeping can't drift between the two call sites.
"""

from datetime import datetime, timezone

from app.modules.tickets.models import Ticket, TicketStatus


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
