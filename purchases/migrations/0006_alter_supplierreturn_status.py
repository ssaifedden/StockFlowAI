# Add a terminal state for supplier returns that are cancelled before approval.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("purchases", "0005_alter_goodsreceipt_status"),
    ]

    operations = [
        migrations.AlterField(
            model_name="supplierreturn",
            name="status",
            field=models.CharField(
                choices=[
                    ("PENDING_APPROVAL", "Pending approval"),
                    ("COMPLETED", "Completed"),
                    ("CANCELLED", "Cancelled"),
                ],
                default="PENDING_APPROVAL",
                max_length=24,
            ),
        ),
    ]
