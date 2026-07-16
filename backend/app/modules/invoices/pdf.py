"""
Generates a basic PDF for an invoice (spec §7 "GET /invoices/{id}/pdf").

Just enough content to be usable now - invoice number, type, amount,
status, issue date, and validity date. Visual design/branding can be
improved later without touching any other module, since nothing else
depends on how this PDF looks.
"""

from datetime import date
from decimal import Decimal

from fpdf import FPDF


def render_invoice_pdf(
    *,
    number: str,
    invoice_type: str,
    amount: Decimal,
    status: str,
    created_at: date,
    valid_until: date | None,
) -> bytes:
    pdf = FPDF(format="A4")
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, text="Electricity Platform", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 12)
    pdf.cell(0, 8, text=f"{invoice_type.capitalize()} Invoice", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    rows = [
        ("Invoice number:", number),
        ("Amount (Toman):", f"{amount:,.0f}"),
        ("Status:", status.capitalize()),
        ("Issued on:", created_at.isoformat()),
    ]
    if valid_until is not None:
        rows.append(("Valid until:", valid_until.isoformat()))

    for label, value in rows:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(50, 9, text=label, new_x="RIGHT", new_y="TOP")
        pdf.set_font("Helvetica", "", 12)
        pdf.cell(0, 9, text=value, new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())
