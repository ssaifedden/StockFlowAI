from django.db import migrations, models
from django.db.models import Q

class Migration(migrations.Migration):
    initial=True
    dependencies=[]
    operations=[
        migrations.CreateModel(name="Customer",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("company_id",models.BigIntegerField(db_index=True)),("name",models.CharField(max_length=150)),
            ("email",models.EmailField(blank=True,max_length=254)),("phone",models.CharField(blank=True,max_length=30)),
            ("address",models.TextField(blank=True)),("ice",models.CharField(blank=True,max_length=15)),
            ("credit_limit",models.DecimalField(decimal_places=2,default=0,max_digits=14)),
            ("is_active",models.BooleanField(default=True)),("created_at",models.DateTimeField(auto_now_add=True)),
            ("updated_at",models.DateTimeField(auto_now=True)),
        ],options={"db_table":"customers","ordering":["name"],"indexes":[models.Index(fields=["company_id","name"],name="crm_customer_company_name_idx")],"constraints":[models.CheckConstraint(condition=Q(credit_limit__gte=0),name="crm_customer_credit_nonnegative")]}),
        migrations.CreateModel(name="Supplier",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("company_id",models.BigIntegerField(db_index=True)),("name",models.CharField(max_length=150)),
            ("email",models.EmailField(blank=True,max_length=254)),("phone",models.CharField(blank=True,max_length=30)),
            ("address",models.TextField(blank=True)),("ice",models.CharField(blank=True,max_length=15)),
            ("lead_time_days",models.PositiveIntegerField(default=0)),("is_active",models.BooleanField(default=True)),
            ("created_at",models.DateTimeField(auto_now_add=True)),("updated_at",models.DateTimeField(auto_now=True)),
        ],options={"db_table":"suppliers","ordering":["name"],"indexes":[models.Index(fields=["company_id","name"],name="crm_supplier_company_name_idx")]}),
    ]
