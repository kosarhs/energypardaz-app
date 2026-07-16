"""
Invoice endpoints - spec §7 ("Invoices") and §8 behavior notes.

Every endpoint here only ever touches the *current* user's own invoices -
same "plain 404, never 403" rule as `bills`/`purchase`, so a caller can't
use this to probe which invoice numbers/IDs exist for other users.
"""

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.invoices.models import Invoice, InvoiceStatus, InvoiceType
from app.modules.invoices.numbering import generate_unique_invoice_number
from app.modules.invoices.pdf import render_invoice_pdf
from app.modules.invoices.schemas import InvoiceOut, ProformaCreateIn
from app.modules.purchase.models import Order
from app.modules.users.models import User

router = APIRouter(prefix="/invoices", tags=["invoices"])


def _get_owned_invoice_or_404(db: Session, invoice_id: uuid.UUID, user_id: uuid.UUID) -> Invoice:
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id, Invoice.user_id == user_id))
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")
    return invoice


@router.post("/proforma", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
def create_proforma_invoice(
    payload: ProformaCreateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Invoice:
    amount = payload.amount

    if payload.order_id is not None:
        order = db.scalar(select(Order).where(Order.id == payload.order_id, Order.user_id == current_user.id))
        if order is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
        # The order is the source of truth for the price - a client-supplied
        # `amount` alongside a real order_id is always ignored, never trusted.
        amount = order.calculated_price

    number = generate_unique_invoice_number(db)
    valid_until = date.today() + timedelta(days=settings.PROFORMA_VALIDITY_DAYS)

    invoice = Invoice(
        user_id=current_user.id,
        order_id=payload.order_id,
        type=InvoiceType.proforma,
        number=number,
        amount=amount,
        status=InvoiceStatus.open,
        valid_until=valid_until,
    )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)

    invoice.pdf_url = f"/invoices/{invoice.id}/pdf"
    db.commit()
    db.refresh(invoice)

    return invoice


@router.get("", response_model=list[InvoiceOut])
def list_my_invoices(
    status_filter: InvoiceStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Invoice]:
    stmt = select(Invoice).where(Invoice.user_id == current_user.id)
    if status_filter is not None:
        stmt = stmt.where(Invoice.status == status_filter)
    stmt = stmt.order_by(Invoice.created_at.desc())
    return list(db.scalars(stmt))


@router.get("/{invoice_id}/pdf")
def download_invoice_pdf(
    invoice_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    invoice = _get_owned_invoice_or_404(db, invoice_id, current_user.id)

    pdf_bytes = render_invoice_pdf(
        number=invoice.number,
        invoice_type=invoice.type.value,
        amount=invoice.amount,
        status=invoice.status.value,
        created_at=invoice.created_at.date(),
        valid_until=invoice.valid_until,
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="invoice-{invoice.number}.pdf"'},
    )
