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

    def extract(self, *, file_path: str, content_type: str) -> ExtractionOutput:
        """Return proposed values only; never persist purchases, invoices, or stock."""
        ...


def extract_invoice_field_suggestions(page_texts, page_confidences):
    """Extract conservative invoice hints from OCR text; values always need human review."""
    import re
    from statistics import mean

    combined = "\\n".join(page_texts)
    patterns = (
        ("supplier_ice", r"\\b(?:ICE|I\\s*C\\s*E)\\s*[:#-]?\\s*(\\d{15})\\b"),
        ("invoice_number", r"(?i)\\b(?:facture|invoice)\\s*(?:n[°ºo.]?\\s*)?[:#-]?\\s*([A-Z0-9][A-Z0-9./-]{2,})"),
        ("invoice_date", r"(?i)\\b(?:date\\s*(?:de\\s*)?facture|invoice\\s*date|date)\\s*[:#-]?\\s*(\\d{1,2}[./-]\\d{1,2}[./-](?:20)?\\d{2})"),
        ("total_amount", r"(?i)\\b(?:total\\s*(?:ttc|\\u00e0\\s*payer|a\\s*payer)?|net\\s*[\\u00e0a]\\s*payer)\\s*[:#-]?\\s*([0-9][0-9 .,'’]*[0-9])\\s*(MAD|DHS?|EUR)?"),
    )
    fields = []
    for key, pattern in patterns:
        match = re.search(pattern, combined)
        if not match:
            continue
        value = match.group(1).strip()
        if key == "total_amount":
            value = re.sub(r"[^0-9,.]", "", value)
            if "," in value and "." in value:
                value = value.replace(".", "").replace(",", ".") if value.rfind(",") > value.rfind(".") else value.replace(",", "")
            elif "," in value:
                value = value.replace(",", ".") if len(value.rsplit(",", 1)[-1]) <= 2 else value.replace(",", "")
        page_number = next(
            (number for number, text in enumerate(page_texts, start=1) if match.group(0) in text),
            1,
        )
        confidence = next((score for number, score in page_confidences if number == page_number), 0.0)
        confidence = Decimal(str(max(0.0, min(confidence, 1.0)))).quantize(Decimal("0.0001"))
        fields.append(ExtractedValue(
            key=key, value=value, confidence=confidence,
            evidence=match.group(0), page_number=page_number,
        ))
        if key == "total_amount" and match.group(2):
            currency = match.group(2).upper()
            fields.append(ExtractedValue(
                key="currency",
                value="MAD" if currency in ("DH", "DHS") else currency,
                confidence=confidence,
                evidence=match.group(0),
                page_number=page_number,
            ))
    return tuple(fields)


class TesseractOCRProvider:
    """Local OCR adapter for searchable text and conservative invoice-field suggestions."""

    provider_key = "tesseract"

    def extract(self, *, file_path: str, content_type: str) -> ExtractionOutput:
        import pytesseract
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
            pages = convert_from_path(str(source), dpi=200, first_page=1, last_page=max_pages)
        elif content_type in ("image/png", "image/jpeg"):
            pages = [Image.open(source).convert("RGB")]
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

        raw_text = "\\n".join(text.strip() for text in page_texts if text.strip())
        fields = extract_invoice_field_suggestions(page_texts, page_confidences)

        return ExtractionOutput(
            raw_text=raw_text,
            language=settings.DOCUMENT_OCR_LANGUAGES,
            fields=tuple(fields),
            provider_version=f"tesseract-{pytesseract.get_tesseract_version()}",
        )


class MockExtractionProvider:
    """Deterministic adapter for development and contract tests; not real OCR."""

    provider_key = "mock"

    def extract(self, *, file_path: str, content_type: str) -> ExtractionOutput:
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
