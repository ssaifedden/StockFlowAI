from django.db import transaction
from django.http import FileResponse
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view

from .models import Document, DocumentExtraction, ExtractedField
from stockflow_common.permissions import HasRequiredPermission
from .serializers import (
    DetailResponseSerializer,
    DocumentArchiveResponseSerializer,
    DocumentExtractionResponseSerializer,
    DocumentProcessResponseSerializer,
    DocumentSerializer,
    ExtractedFieldReviewResponseSerializer,
)
from .review_serializers import (
    ExtractedFieldOutputSerializer,
    ExtractedFieldReviewInputSerializer,
)


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"service": "documents-service", "status": "ok"})


@extend_schema_view(
    get=extend_schema(summary="List the company's documents"),
    post=extend_schema(
        summary="Upload a document (PDF, PNG or JPEG)",
        request={"multipart/form-data": DocumentSerializer},
        responses={201: DocumentSerializer, 400: OpenApiResponse(OpenApiTypes.OBJECT, description="Validation errors keyed by field name.")},
    ),
)
class DocumentListCreateView(generics.ListCreateAPIView):
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated, HasRequiredPermission]

    def get_permissions(self):
        self.required_permission = (
            "VIEW_DOCUMENTS"
            if self.request.method in ("GET", "HEAD", "OPTIONS")
            else "MANAGE_DOCUMENTS"
        )
        return super().get_permissions()

    def get_queryset(self):
        return Document.objects.filter(company_id=self.request.user.company_id)

    def perform_create(self, serializer):
        serializer.save()


@extend_schema_view(get=extend_schema(summary="Get a document's metadata"))
class DocumentDetailView(generics.RetrieveAPIView):
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated, HasRequiredPermission]
    required_permission = "VIEW_DOCUMENTS"

    def get_queryset(self):
        return Document.objects.filter(company_id=self.request.user.company_id)


class DocumentDownloadView(APIView):
    permission_classes = [IsAuthenticated, HasRequiredPermission]
    required_permission = "VIEW_DOCUMENTS"

    @extend_schema(
        summary="Download the original document file",
        responses={
            (200, "application/pdf"): OpenApiTypes.BINARY,
            (200, "image/png"): OpenApiTypes.BINARY,
            (200, "image/jpeg"): OpenApiTypes.BINARY,
            404: DetailResponseSerializer,
        },
    )
    def get(self, request, document_id):
        document = generics.get_object_or_404(
            Document.objects.filter(company_id=request.user.company_id),
            pk=document_id,
        )
        response = FileResponse(
            document.file.open("rb"),
            as_attachment=True,
            filename=document.original_filename,
            content_type=document.detected_content_type,
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


class DocumentArchiveView(APIView):
    permission_classes = [IsAuthenticated, HasRequiredPermission]
    required_permission = "MANAGE_DOCUMENTS"

    @extend_schema(
        summary="Archive a document",
        request=None,
        responses={200: DocumentArchiveResponseSerializer, 404: DetailResponseSerializer},
    )
    def post(self, request, document_id):
        with transaction.atomic():
            document = generics.get_object_or_404(
                Document.objects.select_for_update().filter(company_id=request.user.company_id),
                pk=document_id,
            )
            if document.status == Document.Status.ARCHIVED:
                return Response({"status": document.status}, status=status.HTTP_200_OK)
            document.status = Document.Status.ARCHIVED
            document.save(update_fields=["status", "updated_at"])
            return Response({"status": document.status}, status=status.HTTP_200_OK)


class DocumentProcessView(APIView):
    """Queue an extraction proposal; this endpoint never creates business records."""

    permission_classes = [IsAuthenticated, HasRequiredPermission]
    required_permission = "MANAGE_DOCUMENTS"

    @extend_schema(
        summary="Queue an OCR extraction for a document",
        request=None,
        responses={
            202: DocumentProcessResponseSerializer,
            400: DetailResponseSerializer,
            404: DetailResponseSerializer,
        },
    )
    def post(self, request, document_id):
        from django.core.exceptions import ObjectDoesNotExist
        from .extraction_services import enqueue_document_extraction

        try:
            extraction = enqueue_document_extraction(
                document_id=document_id,
                company_id=request.user.company_id,
                requested_by=request.user.id,
            )
        except ObjectDoesNotExist:
            return Response({"detail": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {
                "extraction_id": str(extraction.id),
                "document_id": str(document_id),
                "version": extraction.version,
                "status": extraction.status,
                "dispatch": "queued",
            },
            status=status.HTTP_202_ACCEPTED,
        )


class LatestDocumentExtractionView(APIView):
    permission_classes = [IsAuthenticated, HasRequiredPermission]
    required_permission = "VIEW_DOCUMENTS"

    @extend_schema(
        summary="Get the latest extraction of a document",
        responses={200: DocumentExtractionResponseSerializer, 404: DetailResponseSerializer},
    )
    def get(self, request, document_id):
        extraction = (
            DocumentExtraction.objects
            .filter(document_id=document_id, document__company_id=request.user.company_id)
            .prefetch_related("fields")
            .order_by("-version")
            .first()
        )
        if extraction is None:
            return Response({"detail": "Extraction not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "id": str(extraction.id),
            "document_id": str(extraction.document_id),
            "version": extraction.version,
            "status": extraction.status,
            "provider_key": extraction.provider_key,
            "provider_version": extraction.provider_version,
            "language": extraction.language,
            "raw_text": extraction.raw_text,
            "error_code": extraction.error_code,
            "error_message": extraction.error_message,
            "created_at": extraction.created_at,
            "completed_at": extraction.completed_at,
            "fields": ExtractedFieldOutputSerializer(
                extraction.fields.all().order_by("field_key"), many=True
            ).data,
        })


class ExtractedFieldReviewView(APIView):
    permission_classes = [IsAuthenticated, HasRequiredPermission]
    required_permission = "MANAGE_DOCUMENTS"

    @extend_schema(
        summary="Accept, correct or reject an extracted field",
        request=ExtractedFieldReviewInputSerializer,
        responses={
            200: ExtractedFieldReviewResponseSerializer,
            400: OpenApiResponse(OpenApiTypes.OBJECT, description="Validation errors keyed by field name."),
            404: DetailResponseSerializer,
            409: DetailResponseSerializer,
        },
    )
    def post(self, request, document_id, extraction_id, field_id):
        serializer = ExtractedFieldReviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data

        with transaction.atomic():
            extraction = generics.get_object_or_404(
                DocumentExtraction.objects.select_for_update().select_related("document").filter(
                    document_id=document_id,
                    document__company_id=request.user.company_id,
                ),
                pk=extraction_id,
            )
            if extraction.document.status == Document.Status.ARCHIVED:
                return Response(
                    {"detail": "Archived documents cannot be reviewed."},
                    status=status.HTTP_409_CONFLICT,
                )
            if extraction.status != DocumentExtraction.Status.NEEDS_REVIEW:
                return Response(
                    {"detail": "Only extractions awaiting review can be changed."},
                    status=status.HTTP_409_CONFLICT,
                )

            field = generics.get_object_or_404(
                ExtractedField.objects.select_for_update().filter(extraction=extraction),
                pk=field_id,
            )
            if field.review_status != ExtractedField.ReviewStatus.PENDING:
                return Response(
                    {"detail": "This extracted field has already been reviewed."},
                    status=status.HTTP_409_CONFLICT,
                )

            field.review_status = values["review_status"]
            field.reviewed_value = values.get("reviewed_value")
            field.reviewed_by = request.user.id
            field.reviewed_at = timezone.now()
            field.save(update_fields=(
                "review_status", "reviewed_value", "reviewed_by", "reviewed_at"
            ))

            remaining = extraction.fields.filter(
                review_status=ExtractedField.ReviewStatus.PENDING
            ).exists()
            if not remaining:
                rejected = extraction.fields.filter(
                    review_status=ExtractedField.ReviewStatus.REJECTED
                ).exists()
                extraction.status = (
                    DocumentExtraction.Status.REJECTED
                    if rejected else DocumentExtraction.Status.VERIFIED
                )
                extraction.completed_at = timezone.now()
                extraction.save(update_fields=("status", "completed_at"))
                if extraction.status == DocumentExtraction.Status.VERIFIED:
                    Document.objects.filter(
                        pk=document_id, company_id=request.user.company_id
                    ).update(status=Document.Status.VERIFIED)

        return Response({
            "field": ExtractedFieldOutputSerializer(field).data,
            "extraction_status": extraction.status,
        }, status=status.HTTP_200_OK)


class InternalDocumentSnapshotView(APIView):
    """Minimal service-to-service document ownership/status assertion."""
    authentication_classes = []
    permission_classes = []

    def get(self, request, document_id):
        import hmac
        from django.conf import settings
        from rest_framework.exceptions import PermissionDenied

        supplied = request.headers.get("X-Service-Token", "")
        expected = settings.SERVICE_SHARED_SECRET
        if not expected or not supplied or not hmac.compare_digest(supplied, expected):
            raise PermissionDenied("Invalid internal service credential.")
        try:
            company_id = int(request.query_params.get("company_id", ""))
        except (TypeError, ValueError):
            return Response({"detail": "A valid company_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        document = generics.get_object_or_404(
            Document.objects.filter(company_id=company_id),
            pk=document_id,
        )
        return Response({
            "id": str(document.id),
            "company_id": document.company_id,
            "document_type": document.document_type,
            "status": document.status,
        })
