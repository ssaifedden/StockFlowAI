from django.http import FileResponse
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Document
from .permissions import HasDocumentPermission
from .serializers import DocumentSerializer


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"service": "documents-service", "status": "ok"})


class DocumentListCreateView(generics.ListCreateAPIView):
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated, HasDocumentPermission]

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


class DocumentDetailView(generics.RetrieveAPIView):
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated, HasDocumentPermission]
    required_permission = "VIEW_DOCUMENTS"

    def get_queryset(self):
        return Document.objects.filter(company_id=self.request.user.company_id)


class DocumentDownloadView(APIView):
    permission_classes = [IsAuthenticated, HasDocumentPermission]
    required_permission = "VIEW_DOCUMENTS"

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
    permission_classes = [IsAuthenticated, HasDocumentPermission]
    required_permission = "MANAGE_DOCUMENTS"

    def post(self, request, document_id):
        document = generics.get_object_or_404(
            Document.objects.filter(company_id=request.user.company_id),
            pk=document_id,
        )
        if document.status == Document.Status.ARCHIVED:
            return Response({"status": document.status}, status=status.HTTP_200_OK)
        document.status = Document.Status.ARCHIVED
        document.save(update_fields=["status", "updated_at"])
        return Response({"status": document.status}, status=status.HTTP_200_OK)


class DocumentProcessView(APIView):
    """Queue an extraction proposal; this endpoint never creates business records."""

    permission_classes = [IsAuthenticated, HasDocumentPermission]
    required_permission = "MANAGE_DOCUMENTS"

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
