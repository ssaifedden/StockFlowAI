import tempfile
import hashlib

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
