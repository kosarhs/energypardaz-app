"""
Tickets module - spec §7 ("Tickets") and §8 ("Support Tickets").

Support ticketing: create a ticket with an opening message, threaded
replies between customer and staff, and admin-only status/department
routing. See router.py for the exact visibility/RBAC rules.

Not built yet (out of scope for this module - belongs elsewhere):
post-close satisfaction rating, status-change/new-reply notifications
(both `notifications` module concerns), and the admin-wide
`GET/PATCH /admin/tickets` listing (`admin` module).
"""
