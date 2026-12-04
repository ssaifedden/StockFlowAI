from datetime import timedelta
from decimal import Decimal
from django.db.models import Sum, Count
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import EventFact
from .permissions import ReportPermission

class HealthView(APIView):
    authentication_classes=[]
    permission_classes=[AllowAny]
    def get(self,request):return Response({"service":"reporting-service","status":"ok"})

def date_range(params):
    today=timezone.localdate(); raw_from=params.get("date_from");raw_to=params.get("date_to")
    start=parse_date(raw_from) if raw_from else today-timedelta(days=29)
    end=parse_date(raw_to) if raw_to else today
    if (raw_from and start is None) or (raw_to and end is None):raise ValidationError({"date":"Use YYYY-MM-DD."})
    if start>end:raise ValidationError({"date_to":"Must be on or after date_from."})
    return start,end

def facts(request,event_types,start=None,end=None):
    qs=EventFact.objects.filter(company_id=request.user.company_id,event_type__in=event_types)
    if start:qs=qs.filter(occurred_at__date__gte=start)
    if end:qs=qs.filter(occurred_at__date__lte=end)
    return qs

class ProtectedReport(APIView):
    permission_classes=[ReportPermission]
    required_permission="VIEW_REPORTS"

class SalesOverviewView(ProtectedReport):
    required_permission="VIEW_INVOICES"
    def get(self,request):
        start,end=date_range(request.query_params); rows=facts(request,["sales.invoice.issued","sales.invoice.voided"],start,end)
        issued=list(rows.filter(event_type="sales.invoice.issued").values_list("payload",flat=True)); voided=set(rows.filter(event_type="sales.invoice.voided").values_list("payload__invoice_id",flat=True))
        issued=[p for p in issued if p.get("invoice_id") not in voided]
        total=sum((Decimal(p.get("total","0")) for p in issued),Decimal("0"));subtotal=sum((Decimal(p.get("subtotal","0")) for p in issued),Decimal("0"));discount=sum((Decimal(p.get("discount","0")) for p in issued),Decimal("0"));tax=sum((Decimal(p.get("tax_total","0")) for p in issued),Decimal("0"))
        payments=facts(request,["sales.invoice.payment_recorded"],start,end).aggregate(value=Sum("payload__amount"))
        collected=Decimal(str(payments["value"] or "0"))
        return Response({"date_from":start,"date_to":end,"invoice_count":len(issued),"invoiced":total,"collected":collected,"outstanding":total-collected,"subtotal":subtotal,"discounts":discount,"tax":tax,"currency":"MAD","projection":"eventually_consistent"})

class SalesTrendView(ProtectedReport):
    required_permission="VIEW_INVOICES"
    def get(self,request):
        start,end=date_range(request.query_params);period=request.query_params.get("period","day")
        if period not in {"day","month"}:raise ValidationError({"period":"Choose day or month."})
        qs=facts(request,["sales.invoice.issued"],start,end)
        trunc=TruncDate("occurred_at") if period=="day" else TruncMonth("occurred_at")
        rows=qs.annotate(bucket=trunc).values("bucket").annotate(invoice_count=Count("id")).order_by("bucket")
        output=[]
        for row in rows:
            payloads=list(qs.filter(occurred_at__date=row["bucket"] if period=="day" else row["bucket"].date()).values_list("payload",flat=True))
            output.append({"period":row["bucket"],"invoice_count":row["invoice_count"],"invoiced":sum((Decimal(p.get("total","0")) for p in payloads),Decimal("0"))})
        return Response({"period":period,"date_from":start,"date_to":end,"results":output,"projection":"eventually_consistent"})

class TopProductsView(ProtectedReport):
    required_permission="VIEW_INVOICES"
    def get(self,request):
        start,end=date_range(request.query_params)
        try:limit=int(request.query_params.get("limit",10))
        except (TypeError,ValueError):raise ValidationError({"limit":"A valid integer is required."})
        if not 1<=limit<=50:raise ValidationError({"limit":"Must be between 1 and 50."})
        payloads=facts(request,["sales.invoice.issued"],start,end).values_list("payload",flat=True)
        products={}
        for p in payloads:
            for item in p.get("items",[]):
                key=(item.get("product_id"),item.get("product_name"),item.get("sku"))
                current=products.setdefault(key,{"product_id":key[0],"product_name":key[1],"sku":key[2],"quantity_sold":Decimal("0"),"sales_total":Decimal("0")})
                current["quantity_sold"]+=Decimal(item.get("quantity","0"));current["sales_total"]+=Decimal(item.get("subtotal","0"))
        result=sorted(products.values(),key=lambda x:(-x["quantity_sold"],-x["sales_total"]))[:limit]
        return Response({"date_from":start,"date_to":end,"results":result,"projection":"eventually_consistent"})

class InventorySummaryView(ProtectedReport):
    required_permission="VIEW_STOCK"
    def get(self,request):
        qs=facts(request,["inventory.stock_in.completed","inventory.stock_out.completed"])
        units_in=Decimal("0");units_out=Decimal("0");products=set()
        for event_type,payload in qs.values_list("event_type","payload"):
            for item in payload.get("items",[]):
                qty=Decimal(item.get("quantity","0"));products.add(item.get("product_id"))
                if event_type=="inventory.stock_in.completed":units_in+=qty
                else:units_out+=qty
        return Response({"units_received":units_in,"units_issued":units_out,"tracked_products":len(products),"projection":"eventually_consistent","note":"This event projection is movement-based; current stock balances and valuation are not yet represented."})

class PurchasesSummaryView(ProtectedReport):
    required_permission="VIEW_PURCHASES"
    def get(self,request):
        start,end=date_range(request.query_params)
        qs=facts(request,["purchases.order.submitted","purchases.goods_receipt.completed","purchases.supplier_return.requested"],start,end)
        orders=qs.filter(event_type="purchases.order.submitted").count();receipts=qs.filter(event_type="purchases.goods_receipt.completed").count();returns=qs.filter(event_type="purchases.supplier_return.requested").count()
        return Response({"date_from":start,"date_to":end,"order_count":orders,"goods_receipt_count":receipts,"supplier_return_count":returns,"projection":"eventually_consistent","note":"Ordered totals by currency require a dedicated purchase-order financial event."})

class DashboardView(ProtectedReport):
    def get(self,request):
        start,end=date_range(request.query_params)
        sales=SalesOverviewView.as_view()(request._request).data
        purchases=PurchasesSummaryView.as_view()(request._request).data
        inventory=InventorySummaryView.as_view()(request._request).data
        return Response({"date_from":start,"date_to":end,"sales":sales,"inventory":inventory,"purchases":purchases,"projection":"eventually_consistent"})
