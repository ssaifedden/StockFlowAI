from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sales", "0003_invoicing_payments"),
    ]

    operations = [
        migrations.AddField(
            model_name="salesorder",
            name="tax_total",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=14),
        ),
        migrations.AddField(
            model_name="salesorderitem",
            name="tax_rate",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=5),
        ),
        migrations.AddField(
            model_name="salesorderitem",
            name="tax_amount",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=14),
        ),
        migrations.AddField(
            model_name="salesinvoiceitem",
            name="tax_rate",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=5),
        ),
        migrations.AddField(
            model_name="salesinvoiceitem",
            name="tax_amount",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=14),
        ),
    ]
