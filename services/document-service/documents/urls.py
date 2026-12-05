from django.urls import path

from .views import (
    DocumentArchiveView,
    DocumentDetailView,
    DocumentDownloadView,
    DocumentListCreateView,
    DocumentProcessView,
    LatestDocumentExtractionView,
    ExtractedFieldReviewView,
    InternalDocumentSnapshotView,
)

urlpatterns = [
    path("internal/<uuid:document_id>/snapshot/", InternalDocumentSnapshotView.as_view(), name="internal-document-snapshot"),
    path("", DocumentListCreateView.as_view(), name="document-list-create"),
    path("<uuid:document_id>/", DocumentDetailView.as_view(), name="document-detail"),
    path("<uuid:document_id>/download/", DocumentDownloadView.as_view(), name="document-download"),
    path("<uuid:document_id>/archive/", DocumentArchiveView.as_view(), name="document-archive"),
    path("<uuid:document_id>/process/", DocumentProcessView.as_view(), name="document-process"),
    path("<uuid:document_id>/extractions/latest/", LatestDocumentExtractionView.as_view(), name="document-latest-extraction"),
    path("<uuid:document_id>/extractions/<uuid:extraction_id>/fields/<uuid:field_id>/review/", ExtractedFieldReviewView.as_view(), name="document-field-review"),
]
