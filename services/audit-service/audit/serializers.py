"""Schema-only serializers for the OpenAPI document (drf-spectacular).

The audit views return hand-built dictionaries; these classes describe their
keys for Swagger and are never used to validate or render data.
"""
from rest_framework import serializers


class AuditEventResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    event_id = serializers.UUIDField()
    service = serializers.CharField(help_text="Service that recorded the event.")
    company_id = serializers.IntegerField()
    actor_id = serializers.IntegerField(allow_null=True)
    actor_email = serializers.CharField(allow_blank=True)
    action = serializers.CharField()
    resource = serializers.CharField(allow_blank=True)
    method = serializers.CharField(help_text="HTTP method of the audited request.")
    path = serializers.CharField()
    status_code = serializers.IntegerField()
    request_id = serializers.CharField(allow_blank=True)
    ip_address = serializers.IPAddressField(allow_null=True)
    user_agent = serializers.CharField(allow_blank=True)
    metadata = serializers.JSONField()
    created_at = serializers.DateTimeField(help_text="When the audited action happened.")


class AuditEventListResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField(help_text="Number of events in this page (not the total).")
    offset = serializers.IntegerField()
    has_more = serializers.BooleanField(help_text="True when more events follow this page.")
    results = AuditEventResponseSerializer(many=True)
