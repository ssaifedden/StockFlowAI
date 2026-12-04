import json
from datetime import date, datetime, timezone
from decimal import Decimal
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone as dj_timezone
from sales.models import SalesOrder, SalesOrderItem, SalesInvoice, SalesInvoiceItem, InvoicePayment
from eventing.models import enqueue_event

class Command(BaseCommand):
    help = "Seed deterministic Atlas Tech demo sales orders, invoices and payments."
    def add_arguments(self, parser):
        parser.add_argument("--company-id", type=int, required=True)
        parser.add_argument("--customer-map", required=True, help="JSON mapping customer codes to CRM IDs.")
        parser.add_argument("--product-map", required=True, help="JSON mapping SKUs to catalog IDs.")
        parser.add_argument("--fixture", default="/app/demo/atlas-tech-demo.json")
    @transaction.atomic
    def handle(self, *args, **o):
        try:
            data=json.load(open(o["fixture"],encoding="utf-8"))
            customers=json.loads(o["customer_map"]); products=json.loads(o["product_map"])
        except Exception as exc: raise CommandError(f"Invalid fixture or ID map: {exc}")
        cid=o["company_id"]; product_rows={p["sku"]:p for p in data["products"]}
        for row in data["sales_orders"]:
            customer_id=int(customers[row["customer"]]); lines=[]; subtotal=Decimal("0")
            for item in row["lines"]:
                p=product_rows[item["sku"]]; q=Decimal(item["quantity"]); price=Decimal(item["unit_price"]); amount=q*price
                lines.append((int(products[item["sku"]]),p["name"],item["sku"],q,price,amount)); subtotal+=amount
            order,_=SalesOrder.objects.update_or_create(company_id=cid,order_number=row["number"],defaults={
                "customer_id":customer_id,"status":SalesOrder.Status.CONFIRMED,"subtotal":subtotal,"discount":Decimal("0"),
                "total":subtotal,"notes":"Atlas Tech demo order"})
            SalesOrderItem.objects.filter(order=order).delete()
            SalesOrderItem.objects.bulk_create([SalesOrderItem(order=order,product_id=x[0],quantity=x[3],unit_price=x[4],subtotal=x[5]) for x in lines])
            invoice,_=SalesInvoice.objects.update_or_create(company_id=cid,invoice_number=row["invoice"],defaults={
                "order":order,"customer_id":customer_id,"status":(SalesInvoice.Status.PAID if Decimal(row["payment_amount"]) == subtotal else (SalesInvoice.Status.PARTIALLY_PAID if Decimal(row["payment_amount"]) > 0 else SalesInvoice.Status.ISSUED)),
                "currency":"MAD","customer_name":next(c["name"] for c in data["customers"] if c["code"]==row["customer"]),
                "customer_email":next(c["email"] for c in data["customers"] if c["code"]==row["customer"]),
                "issue_date":date.fromisoformat(row["date"]),"due_date":date.fromisoformat(row["date"]),
                "subtotal":subtotal,"discount":Decimal("0"),"tax_total":Decimal("0"),"total":subtotal,
                "amount_paid":Decimal(row["payment_amount"]),"notes":"Atlas Tech demo invoice",
                "issued_at":dj_timezone.now()})
            SalesInvoiceItem.objects.filter(invoice=invoice).delete()
            SalesInvoiceItem.objects.bulk_create([SalesInvoiceItem(invoice=invoice,product_id=x[0],product_name=x[1],sku=x[2],quantity=x[3],unit_price=x[4],subtotal=x[5]) for x in lines])
            if Decimal(row["payment_amount"])>0:
                InvoicePayment.objects.update_or_create(company_id=cid,idempotency_key=f"atlas-demo-{row['invoice']}-payment-1",defaults={
                    "invoice":invoice,"amount":Decimal(row["payment_amount"]),"method":row["payment_method"],
                    "reference":f"DEMO-{row['invoice']}","received_at":dj_timezone.make_aware(datetime.combine(date.fromisoformat(row["date"]),datetime.min.time())),"recorded_by":None})
            event_payload={"company_id":cid,"invoice_id":invoice.pk,"invoice_number":invoice.invoice_number,
                "customer_id":customer_id,"customer_name":invoice.customer_name,"subtotal":str(subtotal),
                "discount":"0.00","tax_total":"0.00","total":str(subtotal),
                "items":[{"product_id":x[0],"product_name":x[1],"sku":x[2],"quantity":str(x[3]),"subtotal":str(x[5])} for x in lines]}
            # Deterministic event existence check makes repeated seeding safe.
            if not __import__("eventing.models",fromlist=["OutboxEvent"]).OutboxEvent.objects.filter(aggregate_type="SalesInvoice",aggregate_id=str(invoice.pk),event_type="sales.invoice.issued",payload__invoice_number=invoice.invoice_number).exists():
                enqueue_event(aggregate_type="SalesInvoice",aggregate_id=invoice.pk,event_type="sales.invoice.issued",payload=event_payload)
            if Decimal(row["payment_amount"])>0:
                pay=InvoicePayment.objects.get(company_id=cid,idempotency_key=f"atlas-demo-{row['invoice']}-payment-1")
                if not __import__("eventing.models",fromlist=["OutboxEvent"]).OutboxEvent.objects.filter(aggregate_type="InvoicePayment",aggregate_id=str(pay.pk),event_type="sales.invoice.payment_recorded").exists():
                    enqueue_event(aggregate_type="InvoicePayment",aggregate_id=pay.pk,event_type="sales.invoice.payment_recorded",payload={"company_id":cid,"invoice_id":invoice.pk,"payment_id":pay.pk,"amount":str(pay.amount),"method":pay.method})
        self.stdout.write(self.style.SUCCESS(f"Sales seeded: {len(data['sales_orders'])} orders, invoices and idempotent payments for company {cid}."))
