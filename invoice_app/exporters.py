"""Export invoice records to CSV, Excel and PDF."""
from __future__ import annotations
import csv
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape
from .core import money_text

FIELDS = ["invoice_id", "customer_name", "description", "quantity", "rate", "invoice_date", "due_date",
          "customer_phone", "customer_email", "customer_address", "discount_percent", "tax_percent",
          "subtotal", "discount_amount", "tax_amount", "total", "amount_paid", "balance", "payment_status", "notes"]


def export_csv(records: list[dict[str, Any]], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for record in records:
            row = dict(record)
            for key in ("rate", "discount_percent", "tax_percent", "subtotal", "discount_amount", "tax_amount", "total", "amount_paid", "balance"):
                row[key] = money_text(row[key])
            writer.writerow(row)
    return target


def export_excel(records: list[dict[str, Any]], path: str | Path) -> Path:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
    except ImportError:
        raise RuntimeError("Excel export requires openpyxl. Install it with: pip install openpyxl") from None
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    book = Workbook()
    sheet = book.active
    sheet.title = "Invoices"
    sheet.append(FIELDS)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="244062")
    for record in records:
        row = []
        for key in FIELDS:
            value = record[key]
            if key in ("rate", "discount_percent", "tax_percent", "subtotal", "discount_amount", "tax_amount", "total", "amount_paid", "balance"):
                value = money_text(value)
            row.append(value)
        sheet.append(row)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        letter = column[0].column_letter
        sheet.column_dimensions[letter].width = min(max(max(len(str(c.value or "")) for c in column) + 2, 12), 35)
    book.save(target)
    return target


def export_pdf(record: dict[str, Any], path: str | Path, company: dict[str, str] | None = None) -> Path:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    except ImportError:
        raise RuntimeError("PDF export requires reportlab. Install it with: pip install reportlab") from None
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    company = company or {}
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(target), pagesize=A4, rightMargin=42, leftMargin=42, topMargin=42, bottomMargin=42)
    story = [Paragraph(escape(company.get("name", "Your Company")), styles["Title"])]
    if company.get("address"):
        story.append(Paragraph(escape(company["address"]), styles["Normal"]))
    if company.get("gstin"):
        story.append(Paragraph(f"GSTIN: {escape(company['gstin'])}", styles["Normal"]))
    if company.get("phone") or company.get("email"):
        story.append(Paragraph(escape(" | ".join(x for x in (company.get("phone", ""), company.get("email", "")) if x)), styles["Normal"]))
    story += [Spacer(1, 18), Paragraph(f"INVOICE #{record['invoice_id']}", styles["Heading1"]),
              Paragraph(f"Invoice date: {record['invoice_date']} &nbsp;&nbsp; Due date: {record['due_date']}", styles["Normal"]),
              Spacer(1, 12), Paragraph(f"<b>Bill to:</b> {escape(record['customer_name'])}", styles["Normal"])]
    for field in ("customer_address", "customer_phone", "customer_email"):
        if record.get(field): story.append(Paragraph(escape(str(record[field])), styles["Normal"]))
    data = [["Description", "Qty", "Rate", "Amount"],
            [escape(record["description"]), str(record["quantity"]), money_text(record["rate"]), money_text(record["subtotal"])],
            ["Discount", "", f"{money_text(record['discount_percent'])}%", money_text(record["discount_amount"])],
            ["Tax", "", f"{money_text(record['tax_percent'])}%", money_text(record["tax_amount"])],
            ["Total", "", "", money_text(record["total"])],
            ["Amount paid", "", "", money_text(record["amount_paid"])],
            ["Balance due", "", "", money_text(record["balance"])]]
    table = Table(data, colWidths=[230, 55, 90, 100])
    table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#244062")),
                               ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
                               ("GRID", (0,0), (-1,-1), .5, colors.grey), ("ALIGN", (1,1), (-1,-1), "RIGHT"),
                               ("BACKGROUND", (0,-1), (-1,-1), colors.HexColor("#E8EEF5")),
                               ("FONTNAME", (0,-3), (-1,-1), "Helvetica-Bold"), ("PADDING", (0,0), (-1,-1), 8)]))
    story += [Spacer(1, 18), table]
    if record.get("notes"):
        story += [Spacer(1, 18), Paragraph(f"<b>Notes:</b> {escape(record['notes'])}", styles["Normal"])]
    story += [Spacer(1, 24), Paragraph("Thank you for your business.", styles["Italic"])]
    doc.build(story)
    return target
