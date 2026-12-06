"""Provider-neutral OCR contract. Real providers must not mutate business records."""
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol


@dataclass(frozen=True)
class ExtractedValue:
    key: str
    value: Any
    confidence: Decimal | None = None
    evidence: str = ""
    page_number: int | None = None


@dataclass(frozen=True)
class ExtractionOutput:
    raw_text: str = ""
    language: str = ""
    fields: tuple[ExtractedValue, ...] = field(default_factory=tuple)
    provider_version: str = "mock-1"


class ExtractionProvider(Protocol):
    provider_key: str

    def extract(self, *, file_path: str, content_type: str, exclude_ice=()) -> ExtractionOutput:
        """Return proposed values only; never persist purchases, invoices, or stock."""
        ...


AMOUNT = r"([0-9][0-9 .,'\u2019\u00a0\u202f]*[.,]\d{2})(?!\d)"  # invoice amounts carry cents
CURRENCY = r"(MAD|DHS?|EUR|USD)?"


def normalize_amount(raw):
    """'1 234,50' / '1.234,50' / '1,234.50' / '1234.50' -> '1234.50' (None if unreadable)."""
    import re

    value = re.sub(r"[^0-9,.]", "", raw)
    if "," in value and "." in value:
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    elif "," in value:
        value = value.replace(",", ".") if len(value.rsplit(",", 1)[-1]) <= 2 else value.replace(",", "")
    elif value.count(".") > 1:
        head, _, tail = value.rpartition(".")
        value = head.replace(".", "") + "." + tail if len(tail) <= 2 else value.replace(".", "")
    try:
        return f"{Decimal(value):.2f}"
    except Exception:
        return None


# Order matters: the first pattern that matches a key wins.
HEADER_PATTERNS = (
    ("invoice_number", r"(?i)\b(?:facture|invoice)\s*(?:n[°ºo.]?\s*)?[:#-]?\s*([A-Z0-9][A-Z0-9./-]{2,})"),
    ("invoice_date", r"(?i)\b(?:date\s*(?:de\s*)?facture|invoice\s*date|date)\s*[:#-]?\s*(\d{1,2}[./-]\d{1,2}[./-](?:20)?\d{2})"),
    ("order_reference", r"(?i)\b(?:votre\s+|v/\s*)?(?:bon\s+de\s+commande|commande|purchase\s+order|order)\s*(?:n[°ºo.]?\s*)?[:#-]?\s*([A-Z]{1,4}[-/]?\d[A-Z0-9/-]{3,})"),
    ("total_ht", r"(?i)\btotal\s*h\.?\s*t\.?\s*[:#-]?\s*" + AMOUNT),
    # OCR often reads the rate's "%" as "5" or "o", so any single character is accepted there.
    ("total_tax", r"(?i)\b(?:t\.?v\.?a\.?|vat)(?:\s*\d{1,2}(?:[.,]\d+)?\s*(?:%|\S)?)?\s*[:#-]?\s*" + AMOUNT),
    ("total_amount", r"(?i)\b(?:total\s*t\.?t\.?c\.?|net\s*[\u00e0a]\s*payer|total\s*[\u00e0a]\s*payer)\s*[:#-]?\s*" + AMOUNT + r"\s*" + CURRENCY),
    ("total_amount", r"(?i)\btotal\b(?!\s*h\.?\s*t)\s*[:#-]?\s*" + AMOUNT + r"\s*" + CURRENCY),
)
AMOUNT_KEYS = {"total_ht", "total_tax", "total_amount"}
# "SKU  description  x5  2350.00  =  11750.00 MAD"
LINE_PATTERN = (
    r"(?m)^[^A-Za-z0-9\n]*([A-Z]{2,}[A-Z0-9]*(?:-[A-Z0-9]+)+)\s+(.+?)\s+[x\u00d7]\s*(\d+(?:[.,]\d+)?)[.,]?\s+"
    + AMOUNT + r"\s*=\s*" + AMOUNT
)


def clean_ocr_text(text):
    """Undo the spacing mistakes OCR makes inside codes and amounts.

    "BC- 2026-0161" -> "BC-2026-0161", "ZT- PAP- -001" -> "ZT-PAP-001",
    "1450. 00" -> "1450.00", "187. 200,00" -> "187.200,00", "Totai" -> "Total".
    Spaces around a free-standing dash ("SARL - ICE") are kept.
    """
    import re

    text = re.sub(r"(?<=[A-Za-z0-9])-\s*-(?=\s*[A-Za-z0-9])", "-", text)
    text = re.sub(r"(?<=[A-Z0-9])-\s+(?=[A-Za-z0-9])", "-", text)
    text = re.sub(r"(?<=[A-Z0-9])\s+-(?=[A-Z0-9])", "-", text)
    text = re.sub(r"(\d[.,])\s+(\d{2})(?!\d)", r"\1\2", text)
    text = re.sub(r"(\d[.,])\s+(\d{3}[.,])", r"\1\2", text)
    text = re.sub(r"(?i)\btota[il1|]\b", "Total", text)
    return text


def extract_invoice_field_suggestions(page_texts, page_confidences, exclude_ice=()):
    """Extract conservative invoice hints from OCR text; values always need human review.

    ``exclude_ice`` holds the buyer's own ICE so the supplier's is picked even when the
    invoice prints both.
    """
    import re

    page_texts = [clean_ocr_text(text) for text in page_texts]
    combined = "\n".join(page_texts)

    def located(evidence):
        page_number = next(
            (number for number, text in enumerate(page_texts, start=1) if evidence in text), 1
        )
        confidence = next((score for number, score in page_confidences if number == page_number), 0.0)
        confidence = Decimal(str(max(0.0, min(confidence, 1.0)))).quantize(Decimal("0.0001"))
        return page_number, confidence

    fields = []
    found = set()

    excluded = {str(value) for value in exclude_ice if value}
    for match in re.finditer(r"\b(?:ICE|I\s*C\s*E)\s*[:#-]?\s*(\d{15})\b", combined):
        if match.group(1) not in excluded:
            page_number, confidence = located(match.group(0))
            fields.append(ExtractedValue("supplier_ice", match.group(1), confidence, match.group(0), page_number))
            found.add("supplier_ice")
            break

    for key, pattern in HEADER_PATTERNS:
        if key in found:
            continue
        match = re.search(pattern, combined)
        if not match:
            continue
        value = match.group(1).strip()
        if key in AMOUNT_KEYS:
            value = normalize_amount(value)
            if value is None:
                continue
        page_number, confidence = located(match.group(0))
        fields.append(ExtractedValue(key, value, confidence, match.group(0), page_number))
        found.add(key)
        if key == "total_amount" and match.lastindex and match.lastindex >= 2 and match.group(2):
            currency = match.group(2).upper()
            fields.append(ExtractedValue(
                "currency", "MAD" if currency in ("DH", "DHS") else currency, confidence, match.group(0), page_number
            ))
            found.add("currency")

    if "currency" not in found:
        match = re.search(r"\b(MAD|DHS?|EUR|USD)\b", combined)
        if match:
            page_number, confidence = located(match.group(0))
            value = "MAD" if match.group(1) in ("DH", "DHS") else match.group(1)
            fields.append(ExtractedValue("currency", value, confidence, match.group(0), page_number))

    lines = []
    evidence = []
    for match in re.finditer(LINE_PATTERN, combined):
        unit_price, line_total = normalize_amount(match.group(4)), normalize_amount(match.group(5))
        if unit_price is None or line_total is None:
            continue
        quantity = match.group(3).replace(",", ".")
        lines.append({
            "sku": match.group(1),
            "description": match.group(2).strip(),
            "quantity": f"{Decimal(quantity):.3f}",
            "unit_price": unit_price,
            "line_total": line_total,
        })
        evidence.append(match.group(0).strip())
    if lines:
        page_number, confidence = located(evidence[0])
        fields.append(ExtractedValue("line_items", lines, confidence, "\n".join(evidence)[:2000], page_number))
    return tuple(fields)


def _prepare_scan(image):
    """Photos and scans: greyscale, upscale small images to about 300 dpi, remove speckle noise."""
    from PIL import ImageFilter, ImageOps

    image = ImageOps.grayscale(image)
    if image.width < 2400:
        factor = 2400 / image.width
        image = image.resize((round(image.width * factor), round(image.height * factor)))
    return image.filter(ImageFilter.MedianFilter(3))


class TesseractOCRProvider:
    """Local OCR adapter for searchable text and conservative invoice-field suggestions."""

    provider_key = "tesseract"

    def extract(self, *, file_path: str, content_type: str, exclude_ice=()) -> ExtractionOutput:
        import pytesseract
        from statistics import mean
        from django.conf import settings
        from PIL import Image
        from pdf2image import convert_from_path, pdfinfo_from_path

        from pathlib import Path

        source = Path(file_path)
        if content_type == "application/pdf":
            info = pdfinfo_from_path(str(source))
            page_count = int(info.get("Pages", 0))
            max_pages = max(1, settings.DOCUMENT_OCR_MAX_PAGES)
            if page_count > max_pages:
                raise ValueError(
                    f"PDF contains {page_count} pages; OCR limit is {max_pages} pages."
                )
            pages = convert_from_path(str(source), dpi=200, first_page=1, last_page=page_count)
        elif content_type in ("image/png", "image/jpeg"):
            pages = [_prepare_scan(Image.open(source))]
        else:
            raise ValueError(f"Unsupported OCR content type: {content_type}")

        page_texts = []
        page_confidences = []
        for page_number, image in enumerate(pages, start=1):
            page_texts.append(pytesseract.image_to_string(
                image, lang=settings.DOCUMENT_OCR_LANGUAGES
            ))
            data = pytesseract.image_to_data(
                image, lang=settings.DOCUMENT_OCR_LANGUAGES,
                output_type=pytesseract.Output.DICT,
            )
            scores = [
                float(value) for value in data.get("conf", [])
                if str(value).strip() not in ("", "-1") and float(value) >= 0
            ]
            page_confidences.append((page_number, mean(scores) / 100 if scores else 0.0))

        raw_text = "\n".join(text.strip() for text in page_texts if text.strip())
        fields = extract_invoice_field_suggestions(page_texts, page_confidences, exclude_ice)

        return ExtractionOutput(
            raw_text=raw_text,
            language=settings.DOCUMENT_OCR_LANGUAGES,
            fields=tuple(fields),
            provider_version=f"tesseract-{pytesseract.get_tesseract_version()}",
        )


class MockExtractionProvider:
    """Deterministic adapter for development and contract tests; not real OCR."""

    provider_key = "mock"

    def extract(self, *, file_path: str, content_type: str, exclude_ice=()) -> ExtractionOutput:
        return ExtractionOutput(
            raw_text="",
            language="",
            fields=(),
            provider_version="mock-1",
        )


def get_extraction_provider(provider_key: str | None = None) -> ExtractionProvider:
    """Resolve an explicitly configured provider without silently falling back."""
    from django.conf import settings

    selected = (provider_key or settings.DOCUMENT_EXTRACTION_PROVIDER).strip().lower()
    providers = {
        MockExtractionProvider.provider_key: MockExtractionProvider,
        TesseractOCRProvider.provider_key: TesseractOCRProvider,
    }
    provider_class = providers.get(selected)
    if provider_class is None:
        raise ValueError(
            f"Unsupported document extraction provider '{selected}'. "
            f"Available providers: {', '.join(sorted(providers))}."
        )
    return provider_class()
