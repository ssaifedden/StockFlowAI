from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(name="Category", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("company_id", models.BigIntegerField(db_index=True)),
            ("name", models.CharField(max_length=150)),
            ("description", models.TextField(blank=True)),
            ("is_active", models.BooleanField(default=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
        ], options={"db_table": "categories", "ordering": ["name"], "constraints": [models.UniqueConstraint(fields=("company_id", "name"), name="uq_catalog_category_company_name")]}),
        migrations.CreateModel(name="Product", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("company_id", models.BigIntegerField(db_index=True)),
            ("name", models.CharField(max_length=200)),
            ("sku", models.CharField(max_length=100)),
            ("barcode", models.CharField(blank=True, max_length=100, null=True)),
            ("description", models.TextField(blank=True)),
            ("purchase_price", models.DecimalField(decimal_places=2, max_digits=12)),
            ("selling_price", models.DecimalField(decimal_places=2, max_digits=12)),
            ("unit", models.CharField(default="unit", max_length=30)),
            ("is_active", models.BooleanField(default=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("category", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="products", to="catalog.category")),
        ], options={"db_table": "products", "ordering": ["name"], "constraints": [models.UniqueConstraint(fields=("company_id", "sku"), name="uq_catalog_product_company_sku")]}),
    ]
