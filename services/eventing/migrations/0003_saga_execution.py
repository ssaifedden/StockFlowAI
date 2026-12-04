import uuid
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("eventing", "0002_outbox_retry_schedule")]

    operations = [
        migrations.CreateModel(
            name="SagaExecution",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("saga_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("saga_type", models.CharField(max_length=120)),
                ("aggregate_type", models.CharField(max_length=100)),
                ("aggregate_id", models.CharField(max_length=100)),
                ("company_id", models.BigIntegerField(db_index=True)),
                ("idempotency_key", models.CharField(max_length=160, unique=True)),
                ("status", models.CharField(choices=[("PENDING", "Pending"), ("RUNNING", "Running"), ("RETRY", "Retry scheduled"), ("COMPLETED", "Completed"), ("FAILED", "Failed")], default="PENDING", max_length=16)),
                ("payload", models.JSONField(default=dict)),
                ("attempts", models.PositiveIntegerField(default=0)),
                ("next_attempt_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("lease_expires_at", models.DateTimeField(blank=True, null=True)),
                ("last_error", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={"db_table": "saga_executions"},
        ),
        migrations.AddIndex(
            model_name="sagaexecution",
            index=models.Index(fields=["status", "next_attempt_at"], name="saga_status_retry_idx"),
        ),
        migrations.AddIndex(
            model_name="sagaexecution",
            index=models.Index(fields=["company_id", "created_at"], name="saga_company_created_idx"),
        ),
        migrations.CreateModel(
            name="SagaStep",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("step_key", models.CharField(max_length=120)),
                ("status", models.CharField(choices=[("PENDING", "Pending"), ("RUNNING", "Running"), ("COMPLETED", "Completed"), ("FAILED", "Failed")], default="PENDING", max_length=16)),
                ("request_payload", models.JSONField(default=dict)),
                ("response_payload", models.JSONField(default=dict)),
                ("attempts", models.PositiveIntegerField(default=0)),
                ("last_error", models.TextField(blank=True)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("saga", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="steps", to="eventing.sagaexecution")),
            ],
            options={"db_table": "saga_steps", "ordering": ["id"]},
        ),
        migrations.AddConstraint(
            model_name="sagastep",
            constraint=models.UniqueConstraint(fields=("saga", "step_key"), name="unique_saga_step_key"),
        ),
    ]
