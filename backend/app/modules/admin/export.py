"""
Excel (.xlsx) and PDF export of the two admin reports (sales, support) -
closes the gap flagged after the first pass at `reports.py`: the JSON
endpoints existed, but the owner can't hand a JSON blob to someone outside
the team, so this renders the exact same `SalesReportOut`/`SupportReportOut`
objects into a downloadable file instead.

Kept deliberately simple (one sheet/page of plain tables, no charts or
styling beyond bold headers) - the goal is a real, working export an
owner can open in Excel or a PDF viewer today, not a polished report
template. That's a natural follow-up, not a blocker for "this exists and
works."
"""

from datetime import date
from decimal import Decimal
from io import BytesIO

from fpdf import FPDF
from openpyxl import Workbook
from openpyxl.styles import Font

from app.modules.admin.schemas import SalesReportOut, SupportReportOut


def _period_label(date_from: date | None, date_to: date | None) -> str:
    if date_from is None and date_to is None:
        return "All time"
    return f"{date_from.isoformat() if date_from else '...'} to {date_to.isoformat() if date_to else '...'}"


def _money(value: Decimal) -> str:
    return f"{value:,.2f}"


# ---------------------------------------------------------------------------
# Sales report
# ---------------------------------------------------------------------------


def sales_report_to_xlsx(report: SalesReportOut) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Sales Report"

    bold = Font(bold=True)
    ws["A1"] = "Sales Report"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "Period"
    ws["B2"] = _period_label(report.period.date_from, report.period.date_to)

    rows = [
        ("Metric", "Value"),
        ("Paid order count", report.paid_order_count),
        ("Total revenue (Toman)", float(report.total_revenue)),
        ("Average order value (Toman)", float(report.average_order_value)),
        ("Off-peak kWh sold", float(report.consumption.off_peak_kwh)),
        ("Mid-peak kWh sold", float(report.consumption.mid_peak_kwh)),
        ("Peak kWh sold", float(report.consumption.peak_kwh)),
        ("Total kWh sold", float(report.consumption.total_kwh)),
    ]
    for i, (label, value) in enumerate(rows, start=4):
        ws.cell(row=i, column=1, value=label)
        ws.cell(row=i, column=2, value=value)
        if i == 4:
            ws.cell(row=i, column=1).font = bold
            ws.cell(row=i, column=2).font = bold

    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 20

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def sales_report_to_pdf(report: SalesReportOut) -> bytes:
    pdf = FPDF(format="A4")
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, text="Sales Report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, text=f"Period: {_period_label(report.period.date_from, report.period.date_to)}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    rows = [
        ("Paid order count:", str(report.paid_order_count)),
        ("Total revenue:", f"{_money(report.total_revenue)} Toman"),
        ("Average order value:", f"{_money(report.average_order_value)} Toman"),
        ("Off-peak kWh sold:", f"{report.consumption.off_peak_kwh:,.2f}"),
        ("Mid-peak kWh sold:", f"{report.consumption.mid_peak_kwh:,.2f}"),
        ("Peak kWh sold:", f"{report.consumption.peak_kwh:,.2f}"),
        ("Total kWh sold:", f"{report.consumption.total_kwh:,.2f}"),
    ]
    for label, value in rows:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(65, 9, text=label, new_x="RIGHT", new_y="TOP")
        pdf.set_font("Helvetica", "", 12)
        pdf.cell(0, 9, text=value, new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())


# ---------------------------------------------------------------------------
# Support report
# ---------------------------------------------------------------------------


def support_report_to_xlsx(report: SupportReportOut) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Support Report"

    bold = Font(bold=True)
    ws["A1"] = "Support Report"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "Period"
    ws["B2"] = _period_label(report.period.date_from, report.period.date_to)

    resolution = f"{report.average_resolution_hours:.1f}" if report.average_resolution_hours is not None else "N/A"
    rows = [
        ("Metric", "Value"),
        ("Total tickets", report.total_tickets),
        ("Open tickets", report.open_tickets),
        ("Closed tickets", report.closed_tickets),
        ("Overdue tickets", report.overdue_tickets),
        ("Average resolution time (hours)", resolution),
    ]
    for i, (label, value) in enumerate(rows, start=4):
        ws.cell(row=i, column=1, value=label)
        ws.cell(row=i, column=2, value=value)
        if i == 4:
            ws.cell(row=i, column=1).font = bold
            ws.cell(row=i, column=2).font = bold

    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 20

    ws2 = wb.create_sheet("By Department")
    ws2.append(["Department", "Ticket count"])
    for cell in ws2[1]:
        cell.font = bold
    for row in report.by_department:
        ws2.append([row.department_name, row.ticket_count])
    ws2.column_dimensions["A"].width = 30
    ws2.column_dimensions["B"].width = 15

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def support_report_to_pdf(report: SupportReportOut) -> bytes:
    pdf = FPDF(format="A4")
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, text="Support Report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, text=f"Period: {_period_label(report.period.date_from, report.period.date_to)}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    resolution = f"{report.average_resolution_hours:.1f} hours" if report.average_resolution_hours is not None else "N/A"
    rows = [
        ("Total tickets:", str(report.total_tickets)),
        ("Open tickets:", str(report.open_tickets)),
        ("Closed tickets:", str(report.closed_tickets)),
        ("Overdue tickets:", str(report.overdue_tickets)),
        ("Avg. resolution time:", resolution),
    ]
    for label, value in rows:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(65, 9, text=label, new_x="RIGHT", new_y="TOP")
        pdf.set_font("Helvetica", "", 12)
        pdf.cell(0, 9, text=value, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(6)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 9, text="By department", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(100, 8, text="Department", new_x="RIGHT", new_y="TOP")
    pdf.cell(0, 8, text="Tickets", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    for row in report.by_department:
        pdf.cell(100, 8, text=row.department_name, new_x="RIGHT", new_y="TOP")
        pdf.cell(0, 8, text=str(row.ticket_count), new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())
