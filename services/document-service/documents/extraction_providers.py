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
