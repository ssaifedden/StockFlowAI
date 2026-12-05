from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("eventing", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="outboxevent",
            name="next_attempt_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
        migrations.AddField(
            model_name="outboxevent",
            name="dead_lettered_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
