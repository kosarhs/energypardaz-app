"""
Helper for writing to `audit_logs` - spec §8 ("Audit log of all sensitive
admin actions"). Called from every mutating admin endpoint in router.py.

Deliberately fire-and-forget within the same DB transaction as the action
it's logging (same `db.commit()`) - if the action itself fails, the log
entry never gets written either, which is the correct behavior (no log
entry for an action that didn't actually happen).
"""

import uuid

from sqlalchemy.orm import Session

from app.modules.admin.models import AuditLog


def record_audit_log(
    db: Session,
    *,
    actor_user_id: uuid.UUID,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    meta: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        meta=meta or {},
    )
    db.add(entry)
    return entry
