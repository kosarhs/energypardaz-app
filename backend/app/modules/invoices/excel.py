from io import BytesIO
from openpyxl import load_workbook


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




