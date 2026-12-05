"""French-language Moroccan invoice PDF rendering.

The PDF is generated from the immutable invoice snapshot. Company identity is
read separately from the authentication database because invoice records keep
a scalar company_id across database boundaries.
"""
from decimal import Decimal
from html import escape
from io import BytesIO
import re

from django.conf import settings
from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


NAVY = colors.HexColor("#142B4A")
BLUE = colors.HexColor("#24496F")
GREEN = colors.HexColor("#15966B")
INK = colors.HexColor("#172334")
MUTED = colors.HexColor("#64748B")
PALE = colors.HexColor("#F3F6FA")
BORDER = colors.HexColor("#DCE4ED")
WHITE = colors.white


def _money(value, currency="MAD"):
    amount = Decimal(str(value or 0)).quantize(Decimal("0.01"))
    whole, fraction = f"{abs(amount):,.2f}".split(".")
    whole = whole.replace(",", " ")
    sign = "-" if amount < 0 else ""
    return f"{sign}{whole},{fraction} {currency}"


def _date(value):
    if not value:
        return "—"
    return value.strftime("%d/%m/%Y") if hasattr(value, "strftime") else str(value)


def _text(value, fallback="—"):
    value = str(value or "").strip()
    return escape(value) if value else fallback


def _paragraph(value, style):
    return Paragraph(_text(value), style)


def _page_chrome(canvas, document):
    canvas.saveState()
    width, height = A4
    canvas.setFillColor(NAVY)
    canvas.rect(0, height - 5 * mm, width, 5 * mm, fill=1, stroke=0)
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(18 * mm, 14 * mm, width - 18 * mm, 14 * mm)
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 9 * mm, "STOCKFLOWAI  •  DOCUMENT COMMERCIAL")
    canvas.drawRightString(width - 18 * mm, 9 * mm, f"Page {document.page}")
    canvas.restoreState()


def render_invoice_pdf(invoice, company=None, customer=None):
    """Render an issued invoice as a polished A4 French/Moroccan PDF."""
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=21 * mm,
        title=f"Facture {invoice.invoice_number}",
        author="StockFlowAI",
        subject="Facture commerciale",
    )

    base = getSampleStyleSheet()
    styles = {
        "brand": ParagraphStyle(
            "InvoiceBrand", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=21, leading=24, textColor=NAVY, spaceAfter=1,
        ),
        "subtitle": ParagraphStyle(
            "InvoiceSubtitle", parent=base["Normal"], fontName="Helvetica",
            fontSize=8, leading=11, textColor=MUTED, tracking=1.1,
        ),
        "title": ParagraphStyle(
            "InvoiceTitle", parent=base["Heading1"], fontName="Helvetica-Bold",
            fontSize=18, leading=21, textColor=NAVY, alignment=TA_RIGHT,
        ),
        "label": ParagraphStyle(
            "InvoiceLabel", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=7, leading=9, textColor=MUTED,
        ),
        "value": ParagraphStyle(
            "InvoiceValue", parent=base["Normal"], fontName="Helvetica",
            fontSize=8, leading=11, textColor=INK,
        ),
        "section": ParagraphStyle(
            "InvoiceSection", parent=base["Heading3"], fontName="Helvetica-Bold",
            fontSize=8, leading=10, textColor=BLUE, spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "InvoiceBody", parent=base["BodyText"], fontName="Helvetica",
            fontSize=8, leading=11, textColor=INK,
        ),
        "small": ParagraphStyle(
            "InvoiceSmall", parent=base["BodyText"], fontName="Helvetica",
            fontSize=7, leading=9, textColor=MUTED,
        ),
        "right": ParagraphStyle(
            "InvoiceRight", parent=base["Normal"], fontName="Helvetica",
            fontSize=8, leading=10, textColor=INK, alignment=TA_RIGHT,
        ),
        "right_bold": ParagraphStyle(
            "InvoiceRightBold", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=8, leading=10, textColor=INK, alignment=TA_RIGHT,
        ),
        "total_label": ParagraphStyle(
            "InvoiceTotalLabel", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=10, leading=13, textColor=WHITE,
        ),
        "total_value": ParagraphStyle(
            "InvoiceTotalValue", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=11, leading=13, textColor=WHITE, alignment=TA_RIGHT,
        ),
    }

    seller_name = getattr(company, "name", None) or getattr(
        settings, "INVOICE_ISSUER_NAME", "Votre entreprise"
    )
    seller_address = getattr(company, "address", None)
    seller_email = getattr(company, "email", None)
    seller_phone = getattr(company, "phone", None)
    seller_ice = getattr(company, "ice", None)
    seller_if = getattr(settings, "INVOICE_ISSUER_IF", "")
    seller_rc = getattr(settings, "INVOICE_ISSUER_RC", "")
    seller_tp = getattr(settings, "INVOICE_ISSUER_TP", "")
    bank_details = getattr(settings, "INVOICE_BANK_DETAILS", "")
    payment_terms = getattr(settings, "INVOICE_PAYMENT_TERMS", "")

    story = []
    masthead = Table(
        [[
            [
                Paragraph("STOCKFLOWAI", styles["brand"]),
                Paragraph("GESTION COMMERCIALE  •  FACTURATION", styles["subtitle"]),
            ],
            Paragraph("FACTURE", styles["title"]),
        ]],
        colWidths=[92 * mm, 84 * mm],
    )
    masthead.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LINEBELOW", (0, 0), (-1, -1), 1.2, GREEN),
    ]))
    story.extend([masthead, Spacer(1, 7 * mm)])

    invoice_meta = Table(
        [[
            Paragraph(f"<b>N°</b>  {_text(invoice.invoice_number)}", styles["body"]),
            Paragraph(f"<b>DATE D'ÉMISSION</b><br/>{_date(invoice.issue_date)}", styles["body"]),
            Paragraph(f"<b>ÉCHÉANCE</b><br/>{_date(invoice.due_date)}", styles["body"]),
            Paragraph(f"<b>STATUT</b><br/>{_text({'ISSUED': 'ÉMISE', 'PARTIALLY_PAID': 'PARTIELLEMENT PAYÉE', 'PAID': 'PAYÉE', 'VOID': 'ANNULÉE'}.get(invoice.status, invoice.status))}", styles["body"]),
        ]],
        colWidths=[54 * mm, 42 * mm, 38 * mm, 40 * mm],
    )
    invoice_meta.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.extend([invoice_meta, Spacer(1, 7 * mm)])

    seller_lines = [
        Paragraph("VENDEUR", styles["section"]),
        Paragraph(f"<b>{_text(seller_name)}</b>", styles["body"]),
    ]
    for value in (seller_address, seller_phone, seller_email):
        if value:
            seller_lines.append(Paragraph(_text(value), styles["small"]))
    identifiers = []
    for label, value in (("ICE", seller_ice), ("IF", seller_if), ("RC", seller_rc), ("TP", seller_tp)):
        if value:
            identifiers.append(f"{label} : {_text(value)}")
    if identifiers:
        seller_lines.append(Paragraph("  •  ".join(identifiers), styles["small"]))

    customer_lines = [
        Paragraph("CLIENT", styles["section"]),
        Paragraph(f"<b>{_text(invoice.customer_name)}</b>", styles["body"]),
    ]
    customer_address = getattr(customer, "address", None)
    customer_phone = getattr(customer, "phone", None)
    customer_email = invoice.customer_email or getattr(customer, "email", None)
    customer_ice = getattr(customer, "ice", None)
    for value in (customer_address, customer_phone, customer_email):
        if value:
            customer_lines.append(Paragraph(_text(value), styles["small"]))
    if customer_ice:
        customer_lines.append(Paragraph(f"ICE : {_text(customer_ice)}", styles["small"]))
    parties = Table([[seller_lines, customer_lines]], colWidths=[87 * mm, 87 * mm])
    parties.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#F7FAFC")),
        ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#F7FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.extend([parties, Spacer(1, 8 * mm)])

    item_rows = [[
        Paragraph("<b>DÉSIGNATION</b>", styles["small"]),
        Paragraph("<b>RÉF.</b>", styles["small"]),
        Paragraph("<b>QTÉ</b>", styles["small"]),
        Paragraph("<b>PU HT</b>", styles["small"]),
        Paragraph("<b>TVA %</b>", styles["small"]),
        Paragraph("<b>TVA</b>", styles["small"]),
        Paragraph("<b>TOTAL HT</b>", styles["small"]),
    ]]
    for item in invoice.items.all():
        quantity = Decimal(str(item.quantity))
        quantity_text = f"{quantity:,.3f}".replace(",", " ").rstrip("0").rstrip(".")
        item_rows.append([
            Paragraph(_text(item.product_name), styles["body"]),
            Paragraph(_text(item.sku), styles["small"]),
            Paragraph(quantity_text, styles["right"]),
            Paragraph(_money(item.unit_price, invoice.currency), styles["right"]),
            Paragraph(f"{Decimal(str(item.tax_rate)):,.2f}%", styles["right"]),
            Paragraph(_money(item.tax_amount, invoice.currency), styles["right"]),
            Paragraph(_money(item.subtotal, invoice.currency), styles["right_bold"]),
        ])

    items_table = Table(
        item_rows,
        repeatRows=1,
        colWidths=[48 * mm, 20 * mm, 14 * mm, 25 * mm, 14 * mm, 22 * mm, 31 * mm],
        hAlign="LEFT",
    )
    items_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("TEXTCOLOR", (0, 1), (-1, -1), INK),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]),
        ("LINEBELOW", (0, 0), (-1, 0), 1, GREEN),
        ("LINEBELOW", (0, 1), (-1, -1), 0.35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.extend([items_table, Spacer(1, 7 * mm)])

    net_before_tax = Decimal(str(invoice.subtotal)) - Decimal(str(invoice.discount))
    totals_rows = [
        [Paragraph("Total HT", styles["body"]), Paragraph(_money(invoice.subtotal, invoice.currency), styles["right"])],
        [Paragraph("Remise", styles["body"]), Paragraph(f"- {_money(invoice.discount, invoice.currency)}", styles["right"])],
        [Paragraph("Net HT", styles["body"]), Paragraph(_money(net_before_tax, invoice.currency), styles["right"])],
        [Paragraph("TVA (montant enregistré)", styles["body"]), Paragraph(_money(invoice.tax_total, invoice.currency), styles["right"])],
    ]
    totals_table = Table(totals_rows, colWidths=[54 * mm, 40 * mm], hAlign="RIGHT")
    totals_table.setStyle(TableStyle([
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, 2), (-1, 2), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    total_banner = Table(
        [[
            Paragraph("TOTAL À PAYER", styles["total_label"]),
            Paragraph(_money(invoice.total, invoice.currency), styles["total_value"]),
        ]],
        colWidths=[54 * mm, 40 * mm],
        hAlign="RIGHT",
    )
    total_banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LINEBEFORE", (0, 0), (0, 0), 3, GREEN),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))
    story.extend([totals_table, total_banner, Spacer(1, 5 * mm)])

    paid = Decimal(str(invoice.amount_paid))
    outstanding = Decimal(str(invoice.total)) - paid
    balance_rows = [[
        Paragraph(f"Montant réglé : <b>{_money(paid, invoice.currency)}</b>", styles["body"]),
        Paragraph(f"Reste à payer : <b>{_money(outstanding, invoice.currency)}</b>", styles["right"]),
    ]]
    balance = Table(balance_rows, colWidths=[88 * mm, 88 * mm])
    balance.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(balance)

    if payment_terms or bank_details or invoice.notes:
        story.append(Spacer(1, 7 * mm))
        story.append(Paragraph("INFORMATIONS DE RÈGLEMENT", styles["section"]))
        if payment_terms:
            story.append(Paragraph(f"Conditions : {_text(payment_terms)}", styles["small"]))
        if bank_details:
            story.append(Paragraph(f"Coordonnées bancaires : {_text(bank_details)}", styles["small"]))
        if invoice.notes:
            story.append(Paragraph(f"Note : {_text(invoice.notes)}", styles["small"]))

    story.extend([
        Spacer(1, 7 * mm),
        Paragraph(
            "Merci pour votre confiance. Ce document est généré à partir des données "
            "de la facture enregistrée dans StockFlowAI. La TVA affichée correspond uniquement "
            "au montant enregistré ; son calcul automatique et la validation des mentions "
            "fiscales restent à configurer. Les mentions commerciales doivent être "
            "complétées dans le profil de votre entreprise.",
            styles["small"],
        ),
    ])

    document.build(story, onFirstPage=_page_chrome, onLaterPages=_page_chrome)
    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    # Invoice numbers are business data; never interpolate them raw into an
    # HTTP header where quotes, separators, or control characters could alter it.
    safe_number = re.sub(r"[^A-Za-z0-9._-]+", "-", str(invoice.invoice_number)).strip(".-_")
    safe_number = safe_number[:80] or "invoice"
    response["Content-Disposition"] = f'attachment; filename="{safe_number}.pdf"'
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
