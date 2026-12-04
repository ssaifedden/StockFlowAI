import uuid

from django.db import models


class OutboxEvent(models.Model):
    event_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    aggregate_type = models.CharField(max_length=100)
    aggregate_id = models.CharField(max_length=100)
    event_type = models.CharField(max_length=160)
    payload = models.JSONField(default=dict)
    occurred_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True, db_index=True)
    dead_lettered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "event_outbox"
        ordering = ["occurred_at"]
        indexes = [models.Index(fields=["published_at", "occurred_at"], name="outbox_publish_idx")]


class InboxEvent(models.Model):
    event_id = models.UUIDField()
    consumer = models.CharField(max_length=120)
    event_type = models.CharField(max_length=160)
    payload = models.JSONField(default=dict)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    error = models.TextField(blank=True)

    class Meta:
        db_table = "event_inbox"
        constraints = [models.UniqueConstraint(fields=["event_id", "consumer"], name="unique_inbox_event_consumer")]
        indexes = [models.Index(fields=["consumer", "processed_at"], name="inbox_consumer_idx")]


def enqueue_event(*, aggregate_type, aggregate_id, event_type, payload):
    return OutboxEvent.objects.create(
        aggregate_type=aggregate_type,
        aggregate_id=str(aggregate_id),
        event_type=event_type,
        payload=payload,
    )
