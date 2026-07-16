"""
Admin module - spec §7 ("Admin") and §8 ("Admin Panel").

Every endpoint requires `dept_admin` or `super_admin` (see router.py for
the one narrower exception - user role changes are `super_admin`-only).
Covers user management (incl. department/agent assignment + activity
history), department CRUD, admin-wide ticket oversight (incl. SLA),
admin-wide transaction viewing, wallet withdrawal approve/reject,
pricing_config edits, an audit trail of every mutating action above
(models.py `AuditLog` / audit.py `record_audit_log`), and sales/support
reports - as JSON (reports.py) and as downloadable Excel/PDF
(export.py, `GET /admin/reports/{sales,support}/export`). Also triggers a
notification (`notifications` module) when a wallet withdrawal is approved
or a ticket's status changes here.

Not built yet (separate, larger features): content/FAQ management,
notification templates, and system settings (active gateway/SMS provider,
transaction thresholds).
"""
