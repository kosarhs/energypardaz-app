"""Generates unique, human-readable invoice tracking numbers (spec §8 - "a unique tracking number")."""

import secrets
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.invoices.models import Invoice

MAX_ATTEMPTS = 5


def _candidate_number() -> str:
    return f"PF-{date.today():%Y%m%d}-{secrets.token_hex(4).upper()}"


def generate_unique_invoice_number(db: Session) -> str:
    for _ in range(MAX_ATTEMPTS):
        candidate = _candidate_number()
        already_taken = db.scalar(select(Invoice.id).where(Invoice.number == candidate))
        if already_taken is None:
            return candidate
    raise RuntimeError("Could not generate a unique invoice number after several attempts.")
