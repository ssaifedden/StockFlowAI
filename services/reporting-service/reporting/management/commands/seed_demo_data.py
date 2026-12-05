import base64, json, uuid
from datetime import datetime, time, timezone
from decimal import Decimal
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from reporting.models import EventFact

NAMESPACE=uuid.UUID("9b37f9ab-c22b-4c0f-9d89-5c0c4c50c8d1")
class Command(BaseCommand):
    help="Build deterministic reporting projections for the Atlas Tech demo tenant."
    def add_arguments(self,parser):
        parser.add_argument("--company-id",type=int,required=True)
        parser.add_argument("--product-map",default=None)
        parser.add_argument("--product-map-base64",default=None)
        parser.add_argument("--fixture",default="/app/demo/atlas-tech-demo.json")
    @transaction.atomic
    def handle(self,*args,**o):
        try:
            data=json.load(open(o["fixture"],encoding="utf-8"))
            products=json.loads(base64.b64decode(o["product_map_base64"]).decode("utf-8")) if o.get("product_map_base64") else json.loads(o["product_map"])
        except Exception as exc: raise CommandError(f"Invalid fixture or product map: {exc}")
        cid=o["company_id"]; facts=[]
        def add(key,kind,day,payload):
            occurred=datetime.combine(datetime.fromisoformat(day).date(),time(12),tzinfo=timezone.utc)
            facts.append(EventFact(event_id=uuid.uuid5(NAMESPACE,f"{cid}:{key}"),event_type=kind,company_id=cid,occurred_at=occurred,payload=payload))
        product_rows={p["sku"]:p for p in data["products"]}
        for row in data["sales_orders"]:
            invoice_id=row["invoice"]; subtotal=Decimal("0"); items=[]
            for line in row["lines"]:
                p=product_rows[line["sku"]]; q=Decimal(line["quantity"]); price=Decimal(line["unit_price"]); sub=q*price; subtotal+=sub
                items.append({"product_id":int(products[line["sku"]]),"product_name":p["name"],"sku":line["sku"],"quantity":str(q),"subtotal":str(sub)})
            add(f"invoice:{invoice_id}","sales.invoice.issued",row["date"],{"invoice_id":invoice_id,"invoice_number":invoice_id,"subtotal":str(subtotal),"discount":"0.00","tax_total":"0.00","total":str(subtotal),"items":items})
            if Decimal(row["payment_amount"])>0:
                add(f"payment:{invoice_id}","sales.invoice.payment_recorded",row["date"],{"invoice_id":invoice_id,"amount":row["payment_amount"],"method":row["payment_method"]})
        for row in data["purchase_orders"]:
            total=sum((Decimal(x["quantity"])*Decimal(x["unit_cost"]) for x in row["lines"]),Decimal("0"))
            base={"order_id":row["number"],"order_number":row["number"],"currency":"MAD","subtotal":str(total),"discount":"0.00","total":str(total)}
            add(f"purchase-submitted:{row['number']}","purchases.order.submitted",row["date"],base)
            if row["status"] in ("APPROVED","RECEIVED"):
                add(f"purchase-approved:{row['number']}","purchases.order.approved",row["date"],base)
            if row["status"]=="RECEIVED":
                add(f"receipt:{row['number']}","purchases.goods_receipt.completed",row["date"],base)
        # Opening inventory is represented as stock-in activity, not just balances.
        for p in data["products"]:
            add(f"opening-stock:{p['sku']}","inventory.stock_in.completed","2026-11-10",{"product_id":int(products[p["sku"]]),"quantity":p["initial_stock"],"reference":"ATLAS-DEMO-OPENING"})
        EventFact.objects.bulk_create(facts,ignore_conflicts=True)
        self.stdout.write(self.style.SUCCESS(f"Reporting projection seeded: {len(facts)} deterministic facts for company {cid}."))
