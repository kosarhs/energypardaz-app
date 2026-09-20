"""
Generates a basic PDF for an invoice (spec §7 "GET /invoices/{id}/pdf").

Just enough content to be usable now - invoice number, type, amount,
status, issue date, and validity date. Visual design/branding can be
improved later without touching any other module, since nothing else
depends on how this PDF looks.
"""

from datetime import date
from decimal import Decimal
from typing import Any, Mapping
from pathlib import Path

from fpdf import FPDF

FONT_DIR = Path(__file__).resolve().parent / 'fonts'
FONT_REGULAR = FONT_DIR / 'BNazanin.ttf'
FONT_BOLD = FONT_DIR / 'BNazanin-Bold.ttf'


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


def render_quote_proforma_pdf(*, number: str, purchase_type: str, buyer_name: str, buyer_phone: str, pricing_breakdown: Mapping[str, Any], total_price: Decimal, created_at: date) -> bytes:
    pdf = FPDF(format="A4")
    pdf.add_page()
    pdf.add_font("BNazanin", fname=str(FONT_REGULAR))
    pdf.add_font("BNazanin", style="B", fname=str(FONT_BOLD))
    pdf.set_font("BNazanin", size=14)
    pdf.cell(0, 10, text="Quote Proforma", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("BNazanin", size=11)
    pdf.cell(0, 8, text=f"Proforma No: {number}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, text=f"Date: {created_at.isoformat()}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, text=f"Buyer: {buyer_name}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, text=f"Phone: {buyer_phone}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)
    labels = {"off_peak": "Off Peak", "mid_peak": "Mid Peak", "peak": "Peak", "green": "Green", "uninterruptible": "Uninterruptible"}
    pdf.set_font("BNazanin", size=10)
    pdf.cell(42, 8, text="Product", border=1)
    pdf.cell(28, 8, text="kWh", border=1)
    pdf.cell(38, 8, text="Unit Rate (Rial)", border=1)
    pdf.cell(42, 8, text="Amount (Rial)", border=1, new_x="LMARGIN", new_y="NEXT")
    for key in ("off_peak", "mid_peak", "peak", "green", "uninterruptible"):
        item = pricing_breakdown[key]
        kwh = Decimal(str(item["kwh"]))
        rate = Decimal(str(item["rate"])) * Decimal("10")
        subtotal = Decimal(str(item["subtotal"])) * Decimal("10")
        if kwh <= 0:
            continue
        pdf.cell(42, 8, text=labels[key], border=1)
        pdf.cell(28, 8, text=f"{kwh:,.0f}", border=1)
        pdf.cell(38, 8, text=f"{rate:,.0f}", border=1)
        pdf.cell(42, 8, text=f"{subtotal:,.0f}", border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("BNazanin", "B", 11)
    total_rial = Decimal(str(total_price)) * Decimal("10")
    pdf.cell(108, 10, text="Total (Rial)", border=1)
    pdf.cell(42, 10, text=f"{total_rial:,.0f}", border=1, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())