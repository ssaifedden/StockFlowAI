from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("purchases", "0006_alter_supplierreturn_status"),
    ]

    operations = [
        migrations.AddField(
            model_name="purchaseorder",
            name="tax_total",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=14),
        ),
        migrations.AddField(
            model_name="purchaseorderitem",
            name="tax_rate",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=5),
        ),
        migrations.AddField(
            model_name="purchaseorderitem",
            name="tax_amount",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=14),
        ),
    ]
