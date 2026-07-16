"""
Notifications module - spec §7 ("Notifications") and §8.

`GET /notifications` and `PATCH /notifications/{id}/read` (router.py) are
the only endpoints - there's no "create notification" endpoint, since
notifications are always a side effect of something else happening, never
created directly by a client. `send_notification()` (service.py) is what
every other module calls to trigger one; current trigger points: an OTP
being sent (auth), a deposit/order-payment/withdrawal-approval succeeding
(wallet/purchase/admin), and a ticket's status changing (tickets/admin).

Not built yet: due-date reminders (no recurring/scheduled job runner
exists), real push (PWA service worker) or email delivery, and
admin-editable notification templates (§8) - `template_key` is currently
just a fixed lookup key, with the actual message text hardcoded at each
call site.
"""
