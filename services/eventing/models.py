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


class SagaExecution(models.Model):
    """Durable local record for a cross-service business transaction."""
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RUNNING = "RUNNING", "Running"
        RETRY = "RETRY", "Retry scheduled"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    saga_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    saga_type = models.CharField(max_length=120)
    aggregate_type = models.CharField(max_length=100)
    aggregate_id = models.CharField(max_length=100)
    company_id = models.BigIntegerField(db_index=True)
    idempotency_key = models.CharField(max_length=160, unique=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    payload = models.JSONField(default=dict)
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True, db_index=True)
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "saga_executions"
        indexes = [
            models.Index(fields=["status", "next_attempt_at"], name="saga_status_retry_idx"),
            models.Index(fields=["company_id", "created_at"], name="saga_company_created_idx"),
        ]


class SagaStep(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RUNNING = "RUNNING", "Running"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    saga = models.ForeignKey(SagaExecution, on_delete=models.CASCADE, related_name="steps")
    step_key = models.CharField(max_length=120)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    request_payload = models.JSONField(default=dict)
    response_payload = models.JSONField(default=dict)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "saga_steps"
        constraints = [
            models.UniqueConstraint(fields=["saga", "step_key"], name="unique_saga_step_key"),
        ]
        ordering = ["id"]
