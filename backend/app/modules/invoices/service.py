from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.modules.invoices.models import Invoice, InvoiceStatus, InvoiceType
from app.modules.invoices.numbering import generate_unique_invoice_number
from app.modules.purchase.models import Order


def create_final_invoice_for_order(
    db: Session,
    order: Order,
) -> Invoice:
    """
    Create the final invoice for a completed order.

    Idempotent: if a final invoice already exists for this order,
    return the existing invoice instead of creating a duplicate.
    """
    db.execute(
        update(Invoice)
        .where(
            Invoice.order_id == order.id,
            Invoice.type == InvoiceType.proforma,
            Invoice.status == InvoiceStatus.open,
        )
        .values(status=InvoiceStatus.closed)
    )
    existing = db.scalar(
        select(Invoice).where(
            Invoice.order_id == order.id,
            Invoice.type == InvoiceType.final,
        )
    )

    if existing is not None:
        return existing

    invoice = Invoice(
        user_id=order.user_id,
        order_id=order.id,
        type=InvoiceType.final,
        number=generate_unique_invoice_number(db),
        amount=order.calculated_price,
        status=InvoiceStatus.closed,
        snapshot={
            "purchase_type": order.purchase_type.value,
            "pricing_breakdown": order.pricing_breakdown,
            "period_start": order.period_start.isoformat(),
            "period_end": order.period_end.isoformat(),
        },
    )

    db.add(invoice)
    db.flush()

    invoice.pdf_url = f"/invoices/{invoice.id}/pdf"

    return invoice