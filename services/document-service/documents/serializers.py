import hashlib
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from rest_framework import serializers

from .models import Document


ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
MAX_FILENAME_LENGTH = 255


def inspect_upload(upload):
    if upload.size <= 0:
        raise serializers.ValidationError("The uploaded file is empty.")
    if upload.size > settings.DOCUMENT_MAX_UPLOAD_BYTES:
        raise serializers.ValidationError(
            f"File exceeds the {settings.DOCUMENT_MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit."
        )

    extension = Path(upload.name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise serializers.ValidationError("Only PDF, PNG, and JPEG documents are accepted.")

    upload.seek(0)
    header = upload.read(16)
    upload.seek(0)

    if header.startswith(b"%PDF-"):
        detected_type = "application/pdf"
    elif header.startswith(b"\x89PNG\r\n\x1a\n"):
        detected_type = "image/png"
    elif header.startswith(b"\xff\xd8\xff"):
        detected_type = "image/jpeg"
    else:
        raise serializers.ValidationError("File content does not match a supported PDF or image format.")

    expected_extension = {
        "application/pdf": {".pdf"},
        "image/png": {".png"},
        "image/jpeg": {".jpg", ".jpeg"},
    }[detected_type]
    if extension not in expected_extension:
        raise serializers.ValidationError("File extension does not match the detected file content.")

    digest = hashlib.sha256()
    for chunk in upload.chunks():
        digest.update(chunk)
    upload.seek(0)
    return detected_type, digest.hexdigest()


class DocumentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id", "document_type", "original_filename", "file",
            "detected_content_type", "size_bytes", "sha256", "status",
            "notes", "uploaded_by", "created_at", "updated_at", "download_url",
        ]
        read_only_fields = [
            "id", "original_filename", "detected_content_type", "size_bytes",
            "sha256", "status", "uploaded_by", "created_at", "updated_at",
            "download_url",
        ]

    def get_download_url(self, instance):
        request = self.context.get("request")
        if request is None:
            return None
        return request.build_absolute_uri(f"/api/documents/{instance.pk}/download/")

    def validate_file(self, value):
        detected_type, checksum = inspect_upload(value)
        self._detected_type = detected_type
        self._checksum = checksum
        return value

    def create(self, validated_data):
        upload = validated_data.pop("file")
        request = self.context["request"]
        company_id = request.user.company_id
        original_name = Path(upload.name.replace("\\", "/")).name[:MAX_FILENAME_LENGTH]

        if Document.objects.filter(company_id=company_id, sha256=self._checksum).exists():
            raise serializers.ValidationError({"file": "This exact document has already been uploaded to your company."})

        document = Document(
            **validated_data,
            company_id=company_id,
            original_filename=original_name,
            detected_content_type=self._detected_type,
            size_bytes=upload.size,
            sha256=self._checksum,
            uploaded_by=request.user.id,
        )
        try:
            with transaction.atomic():
                document.file = upload
                document.save(force_insert=True)
            return document
        except IntegrityError as exc:
            # FileField writes to storage before the database INSERT. Remove
            # that object if a concurrent upload wins the unique checksum race.
            if document.file and document.file.name:
                document.file.storage.delete(document.file.name)
            raise serializers.ValidationError(
                {"file": "This exact document has already been uploaded to your company."}
            ) from exc
