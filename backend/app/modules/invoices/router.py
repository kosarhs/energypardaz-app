"""
Invoice endpoints.
"""

import uuid
import subprocess
import tempfile
from pathlib import Path
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.invoices.models import Invoice, InvoiceStatus, InvoiceType
from app.modules.invoices.numbering import generate_unique_invoice_number
from app.modules.invoices.pdf import render_invoice_pdf, render_quote_proforma_pdf
from app.modules.invoices.schemas import (
    InvoiceOut,
    ProformaCreateIn,
    ProformaQuotePdfIn,
)
from app.modules.purchase.models import Order
from app.modules.users.models import User

from app.modules.invoices.excel import (
    render_quote_proforma_excel,
    render_final_invoice_excel,
)

router = APIRouter(prefix="/invoices", tags=["invoices"])

def _convert_excel_to_pdf(excel_bytes: bytes) -> bytes:
    with tempfile.TemporaryDirectory(prefix="invoice-pdf-") as temp_dir:
        temp_path = Path(temp_dir)
        source_path = temp_path / "invoice.xlsx"
        source_path.write_bytes(excel_bytes)

        profile_path = (temp_path / "lo-profile").as_uri()

        try:
            result = subprocess.run(
                [
                    "soffice",
                    f"-env:UserInstallation={profile_path}",
                    "--headless",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    temp_dir,
                    str(source_path),
                ],
                capture_output=True,
                text=True,
                timeout=90,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise HTTPException(
                status_code=500,
                detail="Invoice PDF conversion failed.",
            )

        pdf_path = temp_path / "invoice.pdf"

        if result.returncode != 0 or not pdf_path.exists():
            raise HTTPException(
                status_code=500,
                detail="Invoice PDF conversion failed.",
            )

        return pdf_path.read_bytes()


def _get_owned_invoice_or_404(
    db: Session, invoice_id: uuid.UUID, user_id: uuid.UUID
) -> Invoice:
    invoice = db.scalar(
        select(Invoice).where(
            Invoice.id == invoice_id,
            Invoice.user_id == user_id,
        )
    )
    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invoice not found.",
        )
    return invoice


@router.post(
    "/proforma",
    response_model=InvoiceOut,
    status_code=status.HTTP_201_CREATED,
)
def create_proforma_invoice(
    payload: ProformaCreateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Invoice:
    amount = payload.amount

    if payload.order_id is not None:
        order = db.scalar(
            select(Order).where(
                Order.id == payload.order_id,
                Order.user_id == current_user.id,
            )
        )
        if order is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Order not found.",
            )
        amount = order.calculated_price

    number = generate_unique_invoice_number(db)
    valid_until = date.today() + timedelta(
        days=settings.PROFORMA_VALIDITY_DAYS
    )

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


@router.post("/proforma/quote-pdf")
def download_quote_proforma_pdf(
    payload: ProformaQuotePdfIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    number = generate_unique_invoice_number(db)
    valid_until = date.today() + timedelta(
        days=settings.PROFORMA_VALIDITY_DAYS
    )
    buyer_name = (
        current_user.full_name
        or current_user.username
        or current_user.phone_number
    )

    snapshot = payload.model_dump(mode="json")
    snapshot["buyer_name"] = buyer_name
    snapshot["buyer_phone"] = current_user.phone_number

    invoice = Invoice(
        user_id=current_user.id,
        type=InvoiceType.proforma,
        number=number,
        amount=payload.total_price,
        status=InvoiceStatus.open,
        valid_until=valid_until,
        snapshot=snapshot,
    )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)

    pdf_bytes = render_quote_proforma_pdf(
        number=number,
        purchase_type=payload.purchase_type,
        buyer_name=buyer_name,
        buyer_phone=current_user.phone_number,
        pricing_breakdown=snapshot["pricing_breakdown"],
        total_price=payload.total_price,
        created_at=invoice.created_at.date(),
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f"attachment; filename=proforma-{number}.pdf"
            )
        },
    )


@router.post("/proforma/quote-excel")
def download_quote_proforma_excel(
    payload: ProformaQuotePdfIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    number = generate_unique_invoice_number(db)
    valid_until = date.today() + timedelta(
        days=settings.PROFORMA_VALIDITY_DAYS
    )
    buyer_name = (
        current_user.full_name
        or current_user.username
        or current_user.phone_number
    )

    snapshot = payload.model_dump(mode="json")
    snapshot["buyer_name"] = buyer_name
    snapshot["buyer_phone"] = current_user.phone_number

    invoice = Invoice(
        user_id=current_user.id,
        type=InvoiceType.proforma,
        number=number,
        amount=payload.total_price,
        status=InvoiceStatus.open,
        valid_until=valid_until,
        snapshot=snapshot,
    )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)

    excel_bytes = render_quote_proforma_excel(
        "app/modules/invoices/proforma_template.xlsx",
        snapshot,
    )
    pdf_bytes = _convert_excel_to_pdf(excel_bytes)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f"attachment; filename=proforma-{number}.pdf"
            )
        },
    )

@router.get("", response_model=list[InvoiceOut])
def list_my_invoices(
    status_filter: InvoiceStatus | None = Query(
        default=None,
        alias="status",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Invoice]:
    stmt = select(Invoice).where(Invoice.user_id == current_user.id)

    if status_filter is not None:
        stmt = stmt.where(Invoice.status == status_filter)

    stmt = stmt.order_by(Invoice.created_at.desc())
    return list(db.scalars(stmt))
@router.get("/{invoice_id}/final-excel")
def download_final_invoice_excel(
    invoice_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    invoice = _get_owned_invoice_or_404(
        db,
        invoice_id,
        current_user.id,
    )

    if invoice.type != InvoiceType.final:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This invoice is not a final invoice.",
        )

    if invoice.order_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Final invoice is not linked to an order.",
        )

    order = db.scalar(
        select(Order).where(
            Order.id == invoice.order_id,
            Order.user_id == current_user.id,
        )
    )

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )

    template_path = (
        Path(__file__).resolve().parent
        / "templates"
        / "final_invoice_template.xlsx"
    )

    if not template_path.exists():
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Final invoice template is missing.",
        )

    buyer = {
        "full_name": current_user.full_name,
        "company_name": current_user.company_name,
        "national_id_or_reg": current_user.national_id_or_reg,
        "landline": current_user.landline,
        "phone_number": current_user.phone_number,
        "address": current_user.address,
    }

    excel_bytes = render_final_invoice_excel(
        template_path=str(template_path),
        invoice_number=invoice.number,
        invoice_date=invoice.created_at.date(),
        buyer=buyer,
        snapshot=invoice.snapshot,
    )

    pdf_bytes = _convert_excel_to_pdf(excel_bytes)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="final-invoice-{invoice.number}.pdf"'
            )
        },
    )

@router.get("/{invoice_id}/proforma-excel")
def download_proforma_invoice_excel(
    invoice_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    invoice = _get_owned_invoice_or_404(db, invoice_id, current_user.id)

    if invoice.type != InvoiceType.proforma:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invoice is not a proforma.",
        )

    snapshot = invoice.snapshot
    if (
        not isinstance(snapshot, dict)
        or not isinstance(snapshot.get("pricing_breakdown"), dict)
        or snapshot.get("purchase_type") not in ("cash", "credit")
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Proforma snapshot is incomplete; Excel cannot be generated.",
        )

    template_path = Path(__file__).resolve().parent / "proforma_template.xlsx"
    if not template_path.exists():
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Proforma template is missing.",
        )

    excel_bytes = render_quote_proforma_excel(str(template_path), snapshot)

    pdf_bytes = _convert_excel_to_pdf(excel_bytes)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="proforma-{invoice.number}.pdf"'
            )
        },
    )

@router.get("/{invoice_id}/pdf")
def download_invoice_pdf(
    invoice_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    invoice = _get_owned_invoice_or_404(
        db,
        invoice_id,
        current_user.id,
    )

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
        headers={
            "Content-Disposition": (
                f'inline; filename="invoice-{invoice.number}.pdf"'
            )
        },
    )
