from django.db import migrations


class Migration(migrations.Migration):
    """Join the supplier-invoice and purchase-saga migration branches."""

    dependencies = [
        ("purchases", "0002_supplierinvoicedraft"),
        ("purchases", "0007_purchase_saga_states"),
    ]

    operations = []
