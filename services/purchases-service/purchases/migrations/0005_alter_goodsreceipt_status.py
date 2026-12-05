# Align GoodsReceipt.status choices with the current model.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("purchases", "0004_supplier_return_approval")]

    operations = [
        migrations.AlterField(
            model_name="goodsreceipt",
            name="status",
            field=models.CharField(
                choices=[
                    ("PENDING_APPROVAL", "Pending approval"),
                    ("COMPLETED", "Completed"),
                ],
                default="COMPLETED",
                max_length=16,
            ),
        ),
    ]
