from io import BytesIO
from openpyxl import load_workbook
from decimal import Decimal

def render_quote_proforma_excel(template_path: str, output_data: dict) -> bytes:
    workbook = load_workbook(template_path)
    sheet = workbook.active

    breakdown = output_data["pricing_breakdown"]

    items = [
        ("off_peak", breakdown["off_peak"]),
        ("mid_peak", breakdown["mid_peak"]),
        ("peak", breakdown["peak"]),
        ("green", breakdown["green"]),
        ("uninterruptible", breakdown["uninterruptible"]),
    ]

    for row, (name, item) in enumerate(items, start=23):
        sheet[f"C{row}"] = row - 22
        labels=dict([("off_peak",chr(1705)+chr(1605)+chr(1576)+chr(1575)+chr(1585)+chr(1740)),("mid_peak",chr(1605)+chr(1740)+chr(1575)+chr(1606)+chr(1576)+chr(1575)+chr(1585)+chr(1740)),("peak",chr(1662)+chr(1585)+chr(1605)+chr(1589)+chr(1585)+chr(1601)),("green","برق سبز"),("uninterruptible","برق قطع نشو")]);
        sheet[f"K{row}"] = labels.get(name,name) if sheet[f"K{row}"].__class__.__name__ != "MergedCell" else None
        sheet[f"U{row}"] = item["kwh"]
        sheet[f"X{row}"] = "کیلووات‌ساعت"     
        sheet[f"AA{row}"] = item["rate"]
        sheet[f"AF{row}"] = f"=U{row}*AA{row}"
        sheet[f"AR{row}"] = f"=0.1*AF{row}"
        sheet[f"BD{row}"] = f"=AF{row}+AR{row}"

    total_row = 28

    sheet[f"AF{total_row}"] = f"=SUM(AF23:AF27)"
    sheet[f"AR{total_row}"] = f"=SUM(AR23:AR27)"
    sheet[f"BD{total_row}"] = f"=SUM(BD23:BD27)"

    sheet["Q29"] = "?" if output_data["purchase_type"] == "credit" else "?"
    sheet["L29"] = "?" if output_data["purchase_type"] == "cash" else "?"

    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()

def render_final_invoice_excel(
    template_path: str,
    invoice_number: str,
    invoice_date,
    buyer: dict,
    snapshot: dict,
) -> bytes:
    workbook = load_workbook(template_path)
    sheet = workbook.active

    # شماره و تاریخ فاکتور
    sheet["AY3"] = invoice_number
    sheet["AY5"] = invoice_date

    # اطلاعات خریدار
    buyer_name = buyer.get("company_name") or buyer.get("full_name") or ""
    sheet["L16"] = buyer_name
    sheet["F20"] = buyer.get("address") or ""
    sheet["AF20"] = buyer.get("landline") or ""
    sheet["AZ20"] = buyer.get("phone_number") or ""



    breakdown = snapshot["pricing_breakdown"]

    items = [
        ("off_peak", "کم‌باری"),
        ("mid_peak", "میان‌باری"),
        ("peak", "پرباری"),
        ("green", "برق سبز"),
        ("uninterruptible", "برق قطع‌نشدنی"),
    ]

    for row, (key, label) in enumerate(items, start=23):
        item = breakdown[key]

        sheet[f"C{row}"] = row - 22
        sheet[f"K{row}"] = label
        sheet[f"U{row}"] = item["kwh"]

        # قیمت‌ها و مبالغ قالب رسمی ریالی هستند.
        sheet[f"AA{row}"] = Decimal(str(item["rate"])) * Decimal("10")
        sheet[f"AF{row}"] = f"=U{row}*AA{row}"
        sheet[f"AR{row}"] = f"=0.1*AF{row}"
        sheet[f"BD{row}"] = f"=AF{row}+AR{row}"

    # جمع کل
    sheet["AF28"] = "=SUM(AF23:AF27)"
    sheet["AR28"] = "=SUM(AR23:AR27)"
    sheet["BD28"] = "=SUM(BD23:BD27)"

    # شرایط تسویه
    purchase_type = snapshot.get("purchase_type")

    sheet["L29"] = "☑" if purchase_type == "cash" else "□"
    sheet["Q29"] = "☑" if purchase_type == "credit" else "□"

    if purchase_type == "credit":
        sheet["U29"] = "مهلت پرداخت: "
        sheet["AF29"] = "توضیحات نحوه پرداخت: اعتباری"
    else:
        sheet["AF29"] = "توضیحات نحوه پرداخت: نقدی"

    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()

