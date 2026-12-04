import json
from datetime import date
from decimal import Decimal
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from purchases.models import PurchaseOrder, PurchaseOrderItem, GoodsReceipt, GoodsReceiptItem
from eventing.models import enqueue_event, OutboxEvent

class Command(BaseCommand):
    help = "Seed deterministic Atlas Tech purchase orders and posted receipt history."
    def add_arguments(self, parser):
        parser.add_argument("--company-id", type=int, required=True)
        parser.add_argument("--supplier-map", required=True, help="JSON mapping supplier codes to CRM IDs.")
        parser.add_argument("--product-map", required=True, help="JSON mapping SKUs to catalog IDs.")
        parser.add_argument("--warehouse-id", type=int, required=True)
        parser.add_argument("--fixture", default="/app/demo/atlas-tech-demo.json")
    @transaction.atomic
    def handle(self,*args,o=None,**opts):
        o=opts or o
        try:
            data=json.load(open(o["fixture"],encoding="utf-8")); suppliers=json.loads(o["supplier_map"]); products=json.loads(o["product_map"])
        except Exception as exc: raise CommandError(f"Invalid fixture or ID map: {exc}")
        cid=o["company_id"]; product_rows={p["sku"]:p for p in data["products"]}
        for row in data["purchase_orders"]:
            lines=[]; total=Decimal("0")
            for item in row["lines"]:
                p=product_rows[item["sku"]]; q=Decimal(item["quantity"]); cost=Decimal(item["unit_cost"]); sub=q*cost
                lines.append((int(products[item["sku"]]),p["name"],item["sku"],q,cost,sub)); total+=sub
            status=PurchaseOrder.Status.RECEIVED if row["status"]=="RECEIVED" else PurchaseOrder.Status.APPROVED
            order,_=PurchaseOrder.objects.update_or_create(company_id=cid,order_number=row["number"],defaults={
                "supplier_id":int(suppliers[row["supplier"]]),"status":status,"order_date":date.fromisoformat(row["date"]),
                "currency":"MAD","subtotal":total,"discount":Decimal("0"),"total":total,"notes":"Atlas Tech demo purchase"})
            PurchaseOrderItem.objects.filter(order=order).delete()
            created=PurchaseOrderItem.objects.bulk_create([PurchaseOrderItem(order=order,product_id=x[0],product_name=x[1],sku=x[2],quantity=x[3],received_quantity=x[3] if status==PurchaseOrder.Status.RECEIVED else Decimal("0"),unit_cost=x[4],subtotal=x[5]) for x in lines])
            if status==PurchaseOrder.Status.RECEIVED:
                key=f"atlas-demo-receipt-{row['number']}"
                receipt,_=GoodsReceipt.objects.update_or_create(company_id=cid,idempotency_key=key,defaults={
                    "order":order,"warehouse_id":o["warehouse_id"],"request_hash":f"atlas-demo-{row['number']}-v1",
                    "status":GoodsReceipt.Status.COMPLETED})
                GoodsReceiptItem.objects.filter(receipt=receipt).delete()
                GoodsReceiptItem.objects.bulk_create([GoodsReceiptItem(receipt=receipt,purchase_order_item_id=po_item.pk,product_id=x[0],product_name=x[1],quantity=x[3]) for po_item,x in zip(created,lines)])
            if not OutboxEvent.objects.filter(aggregate_type="PurchaseOrder",aggregate_id=str(order.pk),event_type="purchases.order.demo_seeded").exists():
                enqueue_event(aggregate_type="PurchaseOrder",aggregate_id=order.pk,event_type="purchases.order.demo_seeded",payload={"company_id":cid,"order_id":order.pk,"order_number":order.order_number,"supplier_id":order.supplier_id,"status":order.status,"total":str(total)})
        self.stdout.write(self.style.SUCCESS(f"Purchases seeded: {len(data['purchase_orders'])} purchase orders for company {cid}."))
