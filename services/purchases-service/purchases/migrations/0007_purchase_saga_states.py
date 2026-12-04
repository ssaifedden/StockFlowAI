from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("purchases", "0006_alter_supplierreturn_status")]

    operations = [
        migrations.AlterField(
            model_name="goodsreceipt",
            name="status",
            field=models.CharField(
                choices=[
                    ("PENDING_APPROVAL", "Pending approval"),
                    ("PENDING_INVENTORY", "Pending inventory"),
                    ("COMPLETED", "Completed"),
                ],
                default="COMPLETED",
                max_length=24,
            ),
        ),
        migrations.AlterField(
            model_name="supplierreturn",
            name="status",
            field=models.CharField(
                choices=[
                    ("PENDING_APPROVAL", "Pending approval"),
                    ("PENDING_INVENTORY", "Pending inventory"),
                    ("COMPLETED", "Completed"),
                    ("CANCELLED", "Cancelled"),
                ],
                default="PENDING_APPROVAL",
                max_length=24,
            ),
        ),
    ]
