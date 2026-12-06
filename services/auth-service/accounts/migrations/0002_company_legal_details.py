from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="company",
            name="if_number",
            field=models.CharField(blank=True, default="", max_length=20, verbose_name="Identifiant fiscal (IF)"),
        ),
        migrations.AddField(
            model_name="company",
            name="rc_number",
            field=models.CharField(blank=True, default="", max_length=40, verbose_name="Registre de commerce (RC)"),
        ),
        migrations.AddField(
            model_name="company",
            name="tp_number",
            field=models.CharField(blank=True, default="", max_length=20, verbose_name="Taxe professionnelle (TP)"),
        ),
        migrations.AddField(
            model_name="company",
            name="bank_details",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="company",
            name="payment_terms",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
    ]
