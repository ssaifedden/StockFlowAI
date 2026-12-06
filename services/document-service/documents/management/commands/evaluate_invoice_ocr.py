"""Measure invoice OCR accuracy on generated supplier invoices with a known answer.

    python manage.py evaluate_invoice_ocr --count 30            # clean digital PDFs
    python manage.py evaluate_invoice_ocr --count 30 --scan     # also as simulated scans

Each invoice varies the font, number format, labels and content. The configured
provider (normally ``tesseract``) reads it and every field is compared exactly
with the ground truth. Nothing is stored.
"""
import random
import tempfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from django.core.management.base import BaseCommand

from documents.extraction_providers import get_extraction_provider

FIELDS = (
    "supplier_ice", "invoice_number", "invoice_date", "order_reference",
    "total_ht", "total_tax", "total_amount", "line_items",
)
BUYER_ICE = "002847193000061"
SUPPLIERS = (  # fictional
    ("Atlas Composants SARL", "001224560000038"),
    ("Rif Bureautique", "002045670000051"),
    ("Souss Réseaux SA", "001657930000027"),
    ("Oasis Consommables", "003118540000019"),
)
PRODUCTS = (
    ("ZT-MON-024", "Ecran 24 pouces Full HD", Decimal("1290.00")),
    ("ZT-LAP-002", "Portable 15 pouces Ryzen 7", Decimal("7800.00")),
    ("ZT-ACC-002", "Casque USB avec micro", Decimal("260.00")),
    ("ZT-PAP-001", "Ramette papier A4 80 g", Decimal("38.50")),
    ("ZT-NET-001", "Switch 24 ports gigabit", Decimal("1450.00")),
    ("ZT-UPS-001", "Onduleur 1500 VA", Decimal("1790.00")),
)
FONTS = ("Helvetica", "Times-Roman", "Courier")


def money(value, style):
    value = Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if style == "plain":
        return f"{value:.2f}"
    whole, cents = f"{value:.2f}".split(".")
    groups = f"{int(whole):,}".replace(",", " " if style == "fr" else ".")
    return f"{groups},{cents}"


def make_pdf(lines, font):
    def esc(text):
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    ops = ["BT", "/F1 11 Tf", "15 TL", "50 800 Td"]
    for index, line in enumerate(lines):
        ops += ([f"/F1 15 Tf ({esc(line)}) Tj /F1 11 Tf T* T*"] if index == 0 else [f"({esc(line)}) Tj T*"])
    ops.append("ET")
    stream = "\n".join(ops).encode("cp1252", errors="replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        f"<< /Type /Font /Subtype /Type1 /BaseFont /{font} /Encoding /WinAnsiEncoding >>".encode(),
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def build_corpus(count, seed=2026):
    rng = random.Random(seed)
    corpus = []
    for index in range(count):
        supplier, ice = rng.choice(SUPPLIERS)
        style = rng.choice(("plain", "fr", "de"))
        number = f"F{rng.randint(24, 26)}-{rng.randint(10000, 99999)}"
        date = f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
        order = f"BC-2026-{rng.randint(1, 400):04d}"
        items = []
        for sku, name, price in rng.sample(PRODUCTS, rng.randint(1, 4)):
            quantity = rng.randint(1, 40)
            items.append({
                "sku": sku, "description": name, "quantity": f"{quantity:.3f}",
                "unit_price": f"{price:.2f}", "line_total": f"{price * quantity:.2f}",
            })
        ht = sum(Decimal(item["line_total"]) for item in items)
        tax = (ht * Decimal("0.20")).quantize(Decimal("0.01"))
        ttc = ht + tax
        buyer_first = rng.random() < 0.3
        header = [f"FACTURE N° {number}" if rng.random() < 0.7 else f"Facture No {number}", supplier]
        ice_lines = [f"ICE : {ice}"]
        client = f"Client : Zellige Tech Distribution SARL - ICE {BUYER_ICE}"
        lines = header + ([client] + ice_lines if buyer_first else ice_lines + [client])
        lines += [f"Date : {date}     Votre commande : {order}", ""]
        for item in items:
            lines.append(
                f"{item['sku']}  {item['description']}  x{int(Decimal(item['quantity']))}  "
                f"{money(item['unit_price'], style)}  =  {money(item['line_total'], style)} MAD"
            )
        lines += [
            "", f"Total HT : {money(ht, style)} MAD", f"TVA 20 % : {money(tax, style)} MAD",
            f"Total TTC : {money(ttc, style)} MAD", "", "Reglement : virement a 60 jours.",
        ]
        truth = {
            "supplier_ice": ice, "invoice_number": number, "invoice_date": date, "order_reference": order,
            "total_ht": f"{ht:.2f}", "total_tax": f"{tax:.2f}", "total_amount": f"{ttc:.2f}", "line_items": items,
        }
        corpus.append((make_pdf(lines, FONTS[index % len(FONTS)]), truth))
    return corpus


def _comparable(field, value):
    if field == "line_items" and isinstance(value, list):
        # Matching uses SKU, quantity and prices; free-text descriptions are not compared.
        return [(line.get("sku"), line.get("quantity"), line.get("unit_price"), line.get("line_total")) for line in value]
    return value


def score(pairs):
    """Share of documents where each field is read exactly (line_items: SKU, quantity and prices of every line)."""
    return {
        field: sum(
            1 for truth, found in pairs if _comparable(field, found.get(field)) == _comparable(field, truth[field])
        ) / len(pairs)
        for field in FIELDS
    }


def simulate_scan(pdf_path, rng):
    """Render at 150 dpi, slight rotation, blur and noise: a cheap office scanner."""
    from pdf2image import convert_from_path
    from PIL import ImageFilter

    image = convert_from_path(str(pdf_path), dpi=150)[0].convert("L")
    image = image.rotate(rng.uniform(-1.2, 1.2), expand=True, fillcolor=255)
    image = image.filter(ImageFilter.GaussianBlur(0.6))
    pixels = image.load()
    width, height = image.size
    for _ in range(width * height // 400):
        x, y = rng.randrange(width), rng.randrange(height)
        pixels[x, y] = rng.choice((0, 255))
    out = pdf_path.with_suffix(".png")
    image.save(out)
    return out


class Command(BaseCommand):
    help = "Measure invoice OCR field accuracy on generated invoices with known answers."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=30)
        parser.add_argument("--scan", action="store_true", help="Also evaluate simulated scans (PNG).")
        parser.add_argument("--provider", default=None)

    def handle(self, *args, count, scan, provider, **options):
        extractor = get_extraction_provider(provider)
        rng = random.Random(7)
        modes = ("digital PDF", "simulated scan") if scan else ("digital PDF",)
        results = {mode: [] for mode in modes}
        with tempfile.TemporaryDirectory() as folder:
            for index, (pdf, truth) in enumerate(build_corpus(count)):
                path = Path(folder) / f"invoice-{index}.pdf"
                path.write_bytes(pdf)
                for mode in modes:
                    source, content_type = (path, "application/pdf")
                    if mode == "simulated scan":
                        source, content_type = simulate_scan(path, rng), "image/png"
                    output = extractor.extract(
                        file_path=str(source), content_type=content_type, exclude_ice=(BUYER_ICE,)
                    )
                    results[mode].append((truth, {field.key: field.value for field in output.fields}))

        self.stdout.write(f"Provider: {extractor.provider_key} · {count} generated invoices\n")
        self.stdout.write(f"{'field':<18}" + "".join(f"{mode:>16}" for mode in modes))
        scores = {mode: score(pairs) for mode, pairs in results.items()}
        for field in FIELDS:
            self.stdout.write(f"{field:<18}" + "".join(f"{scores[mode][field]:>15.0%} " for mode in modes))
        for mode in modes:
            overall = sum(scores[mode].values()) / len(FIELDS)
            self.stdout.write(f"overall ({mode}): {overall:.0%}")
