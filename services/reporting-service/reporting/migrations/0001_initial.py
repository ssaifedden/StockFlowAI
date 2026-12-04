from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [migrations.CreateModel(name="EventFact", fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("event_id", models.UUIDField(unique=True)), ("event_type", models.CharField(db_index=True, max_length=160)), ("company_id", models.BigIntegerField(db_index=True)), ("occurred_at", models.DateTimeField(db_index=True)), ("payload", models.JSONField(default=dict))], options={"db_table":"reporting_event_facts"}), migrations.AddIndex(model_name="eventfact", index=models.Index(fields=["company_id","event_type","occurred_at"], name="report_fact_company_type_idx"))]
