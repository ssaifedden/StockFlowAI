from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("purchases", "0003_supplier_returns")]

    operations = [
        migrations.AlterField(
            model_name="supplierreturn",
            name="status",
            field=models.CharField(
                choices=[("PENDING_APPROVAL", "Pending approval"), ("COMPLETED", "Completed")],
                default="PENDING_APPROVAL",
                max_length=24,
            ),
        ),
        migrations.AddField(
            model_name="supplierreturn",
            name="approved_by",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="supplierreturn",
            name="approved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
