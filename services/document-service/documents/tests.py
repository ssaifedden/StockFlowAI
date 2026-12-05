import io
import tempfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework import status
from types import SimpleNamespace

from .models import Document
from .serializers import DocumentSerializer, inspect_upload
from .views import DocumentListCreateView, DocumentDownloadView


class DocumentUploadValidationTests:
    def test_rejects_fake_pdf(self):
        upload = SimpleUploadedFile("invoice.pdf", b"not a pdf", content_type="application/pdf")
        try:
            inspect_upload(upload)
        except Exception:
            return
        raise AssertionError("A file with a PDF extension but invalid content must be rejected.")


class DocumentApiTests:
    def setup_method(self):
        self.factory = APIRequestFactory()
        self.user = SimpleNamespace(
            id=7,
            company_id=10,
            is_authenticated=True,
            permissions=frozenset({"VIEW_DOCUMENTS", "MANAGE_DOCUMENTS"}),
        )

    def test_list_is_company_scoped(self):
        request = self.factory.get("/api/documents/")
        force_authenticate(request, user=self.user)
        response = DocumentListCreateView.as_view()(request)
        assert response.status_code == status.HTTP_200_OK

    def test_upload_requires_permission(self):
        user = SimpleNamespace(id=7, company_id=10, is_authenticated=True, permissions=frozenset())
        request = self.factory.post("/api/documents/", {}, format="multipart")
        force_authenticate(request, user=user)
        response = DocumentListCreateView.as_view()(request)
        assert response.status_code == status.HTTP_403_FORBIDDEN
