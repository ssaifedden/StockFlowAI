import tempfile
import hashlib
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIRequestFactory, force_authenticate

from .models import Document
from .serializers import inspect_upload
from .views import DocumentDownloadView, DocumentListCreateView


class DocumentUploadValidationTests(SimpleTestCase):
    def test_rejects_fake_pdf(self):
        upload = SimpleUploadedFile("invoice.pdf", b"not a pdf", content_type="application/pdf")
        with self.assertRaises(ValidationError):
            inspect_upload(upload)

    def test_rejects_unsupported_extension(self):
        upload = SimpleUploadedFile("invoice.exe", b"%PDF-1.4", content_type="application/pdf")
        with self.assertRaises(ValidationError):
            inspect_upload(upload)


@override_settings(MEDIA_ROOT=tempfile.gettempdir() + "/stockflow-document-tests")
class DocumentApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = type("Principal", (), {
            "id": 7,
            "company_id": 10,
            "is_authenticated": True,
            "permissions": frozenset({"VIEW_DOCUMENTS", "MANAGE_DOCUMENTS"}),
        })()

    def test_list_is_company_scoped(self):
        Document.objects.create(
            company_id=99,
            document_type=Document.DocumentType.SUPPLIER_INVOICE,
            original_filename="other-company.pdf",
            file=SimpleUploadedFile("other-company.pdf", b"%PDF-1.4"),
            detected_content_type="application/pdf",
            size_bytes=8,
            sha256="a" * 64,
            uploaded_by=9,
        )
        request = self.factory.get("/api/documents/")
        force_authenticate(request, user=self.user)
        response = DocumentListCreateView.as_view()(request)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_upload_creates_company_scoped_document(self):
        upload = SimpleUploadedFile("invoice.pdf", b"%PDF-1.4\nsource", content_type="application/pdf")
        request = self.factory.post(
            "/api/documents/",
            {"file": upload, "document_type": Document.DocumentType.SUPPLIER_INVOICE},
            format="multipart",
        )
        force_authenticate(request, user=self.user)
        response = DocumentListCreateView.as_view()(request)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["uploaded_by"], 7)
        self.assertEqual(Document.objects.get().company_id, 10)

    def test_duplicate_file_is_rejected_for_same_company(self):
        payload = b"%PDF-1.4\nidentical-source"
        Document.objects.create(
            company_id=10,
            document_type=Document.DocumentType.SUPPLIER_INVOICE,
            original_filename="first.pdf",
            file=SimpleUploadedFile("first.pdf", payload),
            detected_content_type="application/pdf",
            size_bytes=len(payload),
            sha256=hashlib.sha256(payload).hexdigest(),
            uploaded_by=7,
        )
        second = SimpleUploadedFile("second.pdf", payload)
        request = self.factory.post(
            "/api/documents/",
            {"file": second, "document_type": Document.DocumentType.SUPPLIER_INVOICE},
            format="multipart",
        )
        force_authenticate(request, user=self.user)
        response = DocumentListCreateView.as_view()(request)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_download_cannot_cross_company_boundary(self):
        document = Document.objects.create(
            company_id=99,
            document_type=Document.DocumentType.SUPPLIER_INVOICE,
            original_filename="private.pdf",
            file=SimpleUploadedFile("private.pdf", b"%PDF-1.4"),
            detected_content_type="application/pdf",
            size_bytes=8,
            sha256="b" * 64,
            uploaded_by=9,
        )
        request = self.factory.get(f"/api/documents/{document.pk}/download/")
        force_authenticate(request, user=self.user)
        response = DocumentDownloadView.as_view()(request, document_id=document.pk)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_upload_requires_manage_permission(self):
        user = type("Principal", (), {
            "id": 7, "company_id": 10, "is_authenticated": True,
            "permissions": frozenset({"VIEW_DOCUMENTS"}),
        })()
        upload = SimpleUploadedFile("invoice.pdf", b"%PDF-1.4")
        request = self.factory.post(
            "/api/documents/",
            {"file": upload, "document_type": Document.DocumentType.SUPPLIER_INVOICE},
            format="multipart",
        )
        force_authenticate(request, user=user)
        response = DocumentListCreateView.as_view()(request)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


# These tests check the extraction workflow, not OCR, so they pin the deterministic mock
# provider whatever DOCUMENT_EXTRACTION_PROVIDER the container sets (Compose uses tesseract).
@override_settings(
    MEDIA_ROOT=tempfile.gettempdir() + "/stockflow-extraction-tests", DOCUMENT_EXTRACTION_PROVIDER="mock"
)
class DocumentExtractionFoundationTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.document = Document.objects.create(
            company_id=10,
            document_type=Document.DocumentType.SUPPLIER_INVOICE,
            original_filename="supplier-invoice.pdf",
            file=SimpleUploadedFile("supplier-invoice.pdf", b"%PDF-1.4\nsource"),
            detected_content_type="application/pdf",
            size_bytes=16,
            sha256="c" * 64,
            uploaded_by=7,
        )

    def test_enqueue_creates_version_and_outbox_atomically(self):
        from .extraction_services import enqueue_document_extraction
        from .models import DocumentExtraction, DocumentOutboxEvent

        extraction = enqueue_document_extraction(
            document_id=self.document.pk,
            company_id=10,
            requested_by=7,
        )

        self.document.refresh_from_db()
        self.assertEqual(extraction.version, 1)
        self.assertEqual(extraction.status, DocumentExtraction.Status.QUEUED)
        self.assertEqual(extraction.provider_key, "mock")
        self.assertEqual(self.document.status, Document.Status.QUEUED)
        event = DocumentOutboxEvent.objects.get(aggregate_id=extraction.id)
        self.assertEqual(event.status, DocumentOutboxEvent.Status.PENDING)
        self.assertEqual(event.payload["company_id"], 10)

    def test_enqueue_is_company_scoped(self):
        from django.core.exceptions import ObjectDoesNotExist
        from .extraction_services import enqueue_document_extraction

        with self.assertRaises(ObjectDoesNotExist):
            enqueue_document_extraction(
                document_id=self.document.pk,
                company_id=999,
                requested_by=7,
            )

    def test_each_request_increments_extraction_version(self):
        from .extraction_services import enqueue_document_extraction

        first = enqueue_document_extraction(
            document_id=self.document.pk, company_id=10, requested_by=7
        )
        second = enqueue_document_extraction(
            document_id=self.document.pk, company_id=10, requested_by=7
        )
        self.assertEqual((first.version, second.version), (1, 2))


    def test_process_endpoint_queues_company_document(self):
        from .views import DocumentProcessView
        from .models import DocumentOutboxEvent

        request = self.factory.post(f"/api/documents/{self.document.pk}/process/")
        force_authenticate(request, user=type("Principal", (), {
            "id": 7,
            "company_id": 10,
            "is_authenticated": True,
            "permissions": frozenset({"MANAGE_DOCUMENTS"}),
        })())
        response = DocumentProcessView.as_view()(request, document_id=self.document.pk)

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(response.data["version"], 1)
        self.assertEqual(DocumentOutboxEvent.objects.count(), 1)


    def test_worker_creates_reviewable_proposal_without_business_writes(self):
        from .extraction_services import enqueue_document_extraction
        from .models import DocumentExtraction
        from .management.commands.run_document_extraction_worker import handle_extraction_message

        extraction = enqueue_document_extraction(
            document_id=self.document.pk,
            company_id=10,
            requested_by=7,
        )
        outcome = handle_extraction_message({
            "extraction_id": str(extraction.id),
            "document_id": str(self.document.id),
            "company_id": 10,
            "version": 1,
        })

        extraction.refresh_from_db()
        self.document.refresh_from_db()
        self.assertEqual(outcome, "processed")
        self.assertEqual(extraction.status, DocumentExtraction.Status.NEEDS_REVIEW)
        self.assertEqual(self.document.status, Document.Status.NEEDS_REVIEW)
        self.assertEqual(extraction.fields.count(), 0)

    def test_worker_redelivery_is_idempotent_after_completion(self):
        from .extraction_services import enqueue_document_extraction
        from .management.commands.run_document_extraction_worker import handle_extraction_message

        extraction = enqueue_document_extraction(
            document_id=self.document.pk,
            company_id=10,
            requested_by=7,
        )
        message = {
            "extraction_id": str(extraction.id),
            "document_id": str(self.document.id),
            "company_id": 10,
            "version": 1,
        }
        self.assertEqual(handle_extraction_message(message), "processed")
        self.assertEqual(handle_extraction_message(message), "duplicate")


    def test_review_acceptance_verifies_extraction_and_document(self):
        from .extraction_services import enqueue_document_extraction
        from .models import DocumentExtraction, ExtractedField
        from .views import ExtractedFieldReviewView

        extraction = enqueue_document_extraction(
            document_id=self.document.pk, company_id=10, requested_by=7
        )
        from .management.commands.run_document_extraction_worker import handle_extraction_message
        handle_extraction_message({
            "extraction_id": str(extraction.id),
            "document_id": str(self.document.id),
            "company_id": 10,
            "version": extraction.version,
        })
        extraction.refresh_from_db()
        field = ExtractedField.objects.create(
            extraction=extraction,
            field_key="supplier_ice",
            value="001234567890123",
            confidence="0.9800",
            evidence="ICE: 001234567890123",
            page_number=1,
        )
        request = self.factory.post(
            "/review/",
            {"review_status": "ACCEPTED"},
            format="json",
        )
        force_authenticate(request, user=type("Principal", (), {
            "id": 7, "company_id": 10, "is_authenticated": True,
            "permissions": frozenset({"MANAGE_DOCUMENTS", "VIEW_DOCUMENTS"}),
        })())
        response = ExtractedFieldReviewView.as_view()(
            request,
            document_id=self.document.pk,
            extraction_id=extraction.pk,
            field_id=field.pk,
        )

        extraction.refresh_from_db()
        self.document.refresh_from_db()
        field.refresh_from_db()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(field.review_status, ExtractedField.ReviewStatus.ACCEPTED)
        self.assertEqual(field.reviewed_by, 7)
        self.assertEqual(extraction.status, DocumentExtraction.Status.VERIFIED)
        self.assertEqual(self.document.status, Document.Status.VERIFIED)

    def test_corrected_review_requires_a_value(self):
        from .extraction_services import enqueue_document_extraction
        from .models import ExtractedField
        from .views import ExtractedFieldReviewView

        extraction = enqueue_document_extraction(
            document_id=self.document.pk, company_id=10, requested_by=7
        )
        from .management.commands.run_document_extraction_worker import handle_extraction_message
        handle_extraction_message({
            "extraction_id": str(extraction.id),
            "document_id": str(self.document.id),
            "company_id": 10,
            "version": extraction.version,
        })
        field = ExtractedField.objects.create(
            extraction=extraction, field_key="invoice_number", value="INV-1"
        )
        request = self.factory.post("/review/", {"review_status": "CORRECTED"}, format="json")
        force_authenticate(request, user=type("Principal", (), {
            "id": 7, "company_id": 10, "is_authenticated": True,
            "permissions": frozenset({"MANAGE_DOCUMENTS", "VIEW_DOCUMENTS"}),
        })())
        response = ExtractedFieldReviewView.as_view()(
            request,
            document_id=self.document.pk,
            extraction_id=extraction.pk,
            field_id=field.pk,
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        field.refresh_from_db()
        self.assertEqual(field.review_status, ExtractedField.ReviewStatus.PENDING)

    def test_review_endpoint_is_company_scoped(self):
        from .extraction_services import enqueue_document_extraction
        from .models import ExtractedField
        from .views import ExtractedFieldReviewView

        extraction = enqueue_document_extraction(
            document_id=self.document.pk, company_id=10, requested_by=7
        )
        field = ExtractedField.objects.create(
            extraction=extraction, field_key="invoice_number", value="INV-1"
        )
        request = self.factory.post("/review/", {"review_status": "ACCEPTED"}, format="json")
        force_authenticate(request, user=type("Principal", (), {
            "id": 8, "company_id": 999, "is_authenticated": True,
            "permissions": frozenset({"MANAGE_DOCUMENTS"}),
        })())
        response = ExtractedFieldReviewView.as_view()(
            request,
            document_id=self.document.pk,
            extraction_id=extraction.pk,
            field_id=field.pk,
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class MockExtractionProviderContractTests(SimpleTestCase):
    def test_mock_provider_returns_empty_proposal_without_side_effects(self):
        from .extraction_providers import MockExtractionProvider, ExtractionOutput, get_extraction_provider

        result = get_extraction_provider("mock").extract(
            file_path="/tmp/source.pdf",
            content_type="application/pdf",
        )
        self.assertIsInstance(result, ExtractionOutput)
        self.assertEqual(result.provider_version, "mock-1")
        self.assertEqual(result.fields, ())

    def test_unknown_provider_fails_explicitly(self):
        from .extraction_providers import get_extraction_provider

        with self.assertRaisesMessage(ValueError, "Unsupported document extraction provider"):
            get_extraction_provider("not-configured")

    def test_tesseract_provider_is_registered_without_loading_native_runtime(self):
        from .extraction_providers import TesseractOCRProvider, get_extraction_provider

        self.assertIsInstance(get_extraction_provider("tesseract"), TesseractOCRProvider)

    def test_invoice_parser_suggests_fields_with_evidence_and_confidence(self):
        from .extraction_providers import extract_invoice_field_suggestions

        text = (
            "ICE: 001234567890123\n"
            "FACTURE N° FAC-2026-001\n"
            "Date facture: 05/12/2026\n"
            "Total TTC: 1.234,50 MAD"
        )
        fields = extract_invoice_field_suggestions([text], [(1, 0.8765)])
        values = {field.key: field for field in fields}

        self.assertEqual(values["supplier_ice"].value, "001234567890123")
        self.assertEqual(values["invoice_number"].value, "FAC-2026-001")
        self.assertEqual(values["invoice_date"].value, "05/12/2026")
        self.assertEqual(values["total_amount"].value, "1234.50")
        self.assertEqual(values["currency"].value, "MAD")
        self.assertEqual(values["total_amount"].confidence, Decimal("0.8765"))
        self.assertTrue(values["total_amount"].evidence)

    def test_invoice_parser_reads_order_reference_totals_and_lines(self):
        from .extraction_providers import extract_invoice_field_suggestions

        text = "\n".join([
            "FACTURE N° F26-48213",
            "ICE client : 002847193000061",
            "ICE : 001224560000038",
            "Date : 02/12/2026   Votre commande : BC-2026-0021",
            "ZT-MON-024  Ecran 24 pouces  x12  1 290,00  =  15 480,00 MAD",
            "ZT-DSK-001  PC de bureau  x5  5150.00  =  25750.00 MAD",
            "Total HT : 41 230,00 MAD",
            "TVA 20 % : 8 246,00 MAD",
            "Total TTC : 49 476,00 MAD",
        ])
        values = {
            field.key: field.value
            for field in extract_invoice_field_suggestions([text], [(1, 0.9)], exclude_ice=("002847193000061",))
        }
        self.assertEqual(values["supplier_ice"], "001224560000038")  # not the buyer's own ICE
        self.assertEqual(values["order_reference"], "BC-2026-0021")
        self.assertEqual((values["total_ht"], values["total_tax"]), ("41230.00", "8246.00"))
        self.assertEqual(values["total_amount"], "49476.00")  # TTC, not the HT line above it
        self.assertEqual(
            values["line_items"][0],
            {"sku": "ZT-MON-024", "description": "Ecran 24 pouces", "quantity": "12.000",
             "unit_price": "1290.00", "line_total": "15480.00"},
        )
        self.assertEqual(len(values["line_items"]), 2)

    def test_amount_normalisation(self):
        from .extraction_providers import normalize_amount

        for raw, expected in (("1 234,50", "1234.50"), ("1.234,50", "1234.50"), ("1,234.50", "1234.50"), ("99", "99.00")):
            self.assertEqual(normalize_amount(raw), expected)

    def test_ocr_spacing_mistakes_are_repaired(self):
        from .extraction_providers import clean_ocr_text

        self.assertEqual(clean_ocr_text("Votre commande : BC- 2026-0161"), "Votre commande : BC-2026-0161")
        self.assertEqual(clean_ocr_text("ZT- PAP- -001 x2 1450. 00 = 187. 200,00"), "ZT-PAP-001 x2 1450.00 = 187.200,00")
        self.assertEqual(clean_ocr_text("Totai HT"), "Total HT")
        self.assertEqual(clean_ocr_text("Client SARL - ICE 1"), "Client SARL - ICE 1")

    def test_ocr_evaluation_corpus_has_ground_truth(self):
        from .management.commands.evaluate_invoice_ocr import build_corpus, score

        corpus = build_corpus(3)
        self.assertEqual(len(corpus), 3)
        pdf, truth = corpus[0]
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertIn("order_reference", truth)
        # Scoring the ground truth against itself is perfect.
        perfect = score([(truth, truth)])
        self.assertTrue(all(value == 1.0 for value in perfect.values()))


@override_settings(MEDIA_ROOT=tempfile.gettempdir() + "/stockflow-internal-document-tests", SERVICE_SHARED_SECRET="internal-test-secret")
class InternalDocumentSnapshotTests(TestCase):
    def setUp(self):
        self.document = Document.objects.create(
            company_id=10,
            document_type=Document.DocumentType.SUPPLIER_INVOICE,
            original_filename="verified-invoice.pdf",
            file=SimpleUploadedFile("verified-invoice.pdf", b"%PDF-1.4"),
            detected_content_type="application/pdf",
            size_bytes=8,
            sha256="d" * 64,
            uploaded_by=7,
            status=Document.Status.VERIFIED,
        )

    def test_internal_snapshot_requires_shared_secret(self):
        from .views import InternalDocumentSnapshotView
        factory = APIRequestFactory()
        request = factory.get("/internal/snapshot/?company_id=10")
        response = InternalDocumentSnapshotView.as_view()(request, document_id=self.document.pk)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_internal_snapshot_is_company_scoped_and_returns_verification_state(self):
        from .views import InternalDocumentSnapshotView
        factory = APIRequestFactory()
        request = factory.get(
            "/internal/snapshot/?company_id=10",
            HTTP_X_SERVICE_TOKEN="internal-test-secret",
        )
        response = InternalDocumentSnapshotView.as_view()(request, document_id=self.document.pk)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["company_id"], 10)
        self.assertEqual(response.data["document_type"], "SUPPLIER_INVOICE")
        self.assertEqual(response.data["status"], "VERIFIED")

    def test_internal_snapshot_does_not_leak_other_company_documents(self):
        from .views import InternalDocumentSnapshotView
        factory = APIRequestFactory()
        request = factory.get(
            "/internal/snapshot/?company_id=999",
            HTTP_X_SERVICE_TOKEN="internal-test-secret",
        )
        response = InternalDocumentSnapshotView.as_view()(request, document_id=self.document.pk)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
