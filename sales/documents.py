"""PDF rendering helpers for immutable sales invoice snapshots."""
from io import BytesIO

from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def render_invoice_pdf(invoice):
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Invoice {invoice.invoice_number}",
    )
    styles = getSampleStyleSheet()
    right = ParagraphStyle("Right", parent=styles["Normal"], alignment=TA_RIGHT)
    story = [
        Paragraph("STOCKFLOWAI", styles["Title"]),
        Paragraph("SALES INVOICE", styles["Heading2"]),
        Spacer(1, 5 * mm),
    ]
    details = [
        ["Invoice number", invoice.invoice_number, "Status", invoice.status],
        ["Issue date", str(invoice.issue_date or ""), "Due date", str(invoice.due_date or "")],
        ["Customer", invoice.customer_name, "Customer ID", str(invoice.customer_id)],
        ["Email", invoice.customer_email or "-", "Currency", invoice.currency],
    ]
    detail_table = Table(details, colWidths=[28 * mm, 62 * mm, 25 * mm, 55 * mm])
    detail_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#475569")),
        ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#475569")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([detail_table, Spacer(1, 8 * mm)])
    item_rows = [["Product", "SKU", "Qty", "Unit price", "Subtotal"]]
    for item in invoice.items.all():
        item_rows.append([
            item.product_name, item.sku or "-", str(item.quantity),
            f"{invoice.currency} {item.unit_price:.2f}",
            f"{invoice.currency} {item.subtotal:.2f}",
        ])
    item_table = Table(item_rows, repeatRows=1, colWidths=[65 * mm, 28 * mm, 20 * mm, 32 * mm, 32 * mm])
    item_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
        ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([item_table, Spacer(1, 8 * mm)])
    totals = [
        ["Subtotal", f"{invoice.currency} {invoice.subtotal:.2f}"],
        ["Discount", f"{invoice.currency} {invoice.discount:.2f}"],
        ["Tax", f"{invoice.currency} {invoice.tax_total:.2f}"],
        ["Invoice total", f"{invoice.currency} {invoice.total:.2f}"],
        ["Amount paid", f"{invoice.currency} {invoice.amount_paid:.2f}"],
        ["Outstanding", f"{invoice.currency} {invoice.total - invoice.amount_paid:.2f}"],
    ]
    totals_table = Table(totals, colWidths=[135 * mm, 42 * mm], hAlign="RIGHT")
    totals_table.setStyle(TableStyle([
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTNAME", (0, 3), (-1, 3), "Helvetica-Bold"),
        ("LINEABOVE", (0, 3), (-1, 3), 0.8, colors.HexColor("#1F4E78")),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(totals_table)
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph("Generated from the issued invoice snapshot.", styles["Italic"]))
    document.build(story)
    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{invoice.invoice_number}.pdf"'
    return response
