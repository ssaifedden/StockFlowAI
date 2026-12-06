from datetime import timedelta
from decimal import Decimal
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from .models import EventFact
from .serializers import (
    DashboardResponseSerializer,
    InventorySummaryResponseSerializer,
    PurchasesSummaryResponseSerializer,
    SalesOverviewResponseSerializer,
    SalesTrendResponseSerializer,
    TopProductsResponseSerializer,
)
from stockflow_common.permissions import HasRequiredPermission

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

DATE_RANGE_PARAMETERS=[
    OpenApiParameter("date_from",OpenApiTypes.DATE,description="First day included (YYYY-MM-DD). Defaults to 29 days before today."),
    OpenApiParameter("date_to",OpenApiTypes.DATE,description="Last day included (YYYY-MM-DD). Defaults to today. Must be on or after date_from."),
]
REPORT_VALIDATION_ERROR=OpenApiResponse(OpenApiTypes.OBJECT,description="Invalid query parameter, keyed by parameter name.")

class ProtectedReport(APIView):
    permission_classes=[HasRequiredPermission]
    required_permission="VIEW_REPORTS"

class SalesOverviewView(ProtectedReport):
    required_permission="VIEW_INVOICES"
    @extend_schema(summary="Sales overview for a date range",parameters=DATE_RANGE_PARAMETERS,responses={200:SalesOverviewResponseSerializer,400:REPORT_VALIDATION_ERROR})
    def get(self,request):
        start,end=date_range(request.query_params); rows=facts(request,["sales.invoice.issued","sales.invoice.voided"],start,end)
        issued=list(rows.filter(event_type="sales.invoice.issued").values_list("payload",flat=True))
        invoice_ids=[p.get("invoice_id") for p in issued if p.get("invoice_id") is not None]
        voided=set(EventFact.objects.filter(
            company_id=request.user.company_id,
            event_type="sales.invoice.voided",
            payload__invoice_id__in=invoice_ids,
        ).values_list("payload__invoice_id",flat=True))
        issued=[p for p in issued if p.get("invoice_id") not in voided]
        total=sum((Decimal(p.get("total","0")) for p in issued),Decimal("0"));subtotal=sum((Decimal(p.get("subtotal","0")) for p in issued),Decimal("0"));discount=sum((Decimal(p.get("discount","0")) for p in issued),Decimal("0"));tax=sum((Decimal(p.get("tax_total","0")) for p in issued),Decimal("0"))
        invoice_ids={p.get("invoice_id") for p in issued}
        payment_payloads=facts(request,["sales.invoice.payment_recorded"]).values_list("payload",flat=True)
        collected=sum((Decimal(p.get("amount","0")) for p in payment_payloads if p.get("invoice_id") in invoice_ids),Decimal("0"))
        return Response({"date_from":start,"date_to":end,"invoice_count":len(issued),"invoiced":total,"collected":collected,"outstanding":total-collected,"subtotal":subtotal,"discounts":discount,"tax":tax,"currency":"MAD","projection":"eventually_consistent"})

class SalesTrendView(ProtectedReport):
    required_permission="VIEW_INVOICES"
    @extend_schema(
        summary="Invoiced sales per day or month",
        parameters=[*DATE_RANGE_PARAMETERS,OpenApiParameter("period",str,enum=["day","month"],default="day",description="Bucket size.")],
        responses={200:SalesTrendResponseSerializer,400:REPORT_VALIDATION_ERROR},
    )
    def get(self,request):
        start,end=date_range(request.query_params);period=request.query_params.get("period","day")
        if period not in {"day","month"}:raise ValidationError({"period":"Choose day or month."})
        qs=facts(request,["sales.invoice.issued","sales.invoice.voided"],start,end)
        issued={p.get("invoice_id"):(occurred,p) for occurred,p in qs.filter(event_type="sales.invoice.issued").values_list("occurred_at","payload")}
        invoice_ids=[invoice_id for invoice_id in issued if invoice_id is not None]
        voided=set(EventFact.objects.filter(
            company_id=request.user.company_id,
            event_type="sales.invoice.voided",
            payload__invoice_id__in=invoice_ids,
        ).values_list("payload__invoice_id",flat=True))
        buckets={}
        for invoice_id,(occurred,payload) in issued.items():
            if invoice_id in voided:
                continue
            bucket=occurred.date() if period=="day" else occurred.date().replace(day=1)
            current=buckets.setdefault(bucket,{"invoice_count":0,"invoiced":Decimal("0")})
            current["invoice_count"]+=1
            current["invoiced"]+=Decimal(payload.get("total","0"))
        output=[{"period":bucket,**values} for bucket,values in sorted(buckets.items())]
        return Response({"period":period,"date_from":start,"date_to":end,"results":output,"projection":"eventually_consistent"})

class TopProductsView(ProtectedReport):
    required_permission="VIEW_INVOICES"
    @extend_schema(
        summary="Best-selling products by quantity",
        parameters=[*DATE_RANGE_PARAMETERS,OpenApiParameter("limit",int,default=10,description="Number of products to return, 1 to 50.")],
        responses={200:TopProductsResponseSerializer,400:REPORT_VALIDATION_ERROR},
    )
    def get(self,request):
        start,end=date_range(request.query_params)
        try:limit=int(request.query_params.get("limit",10))
        except (TypeError,ValueError):raise ValidationError({"limit":"A valid integer is required."})
        if not 1<=limit<=50:raise ValidationError({"limit":"Must be between 1 and 50."})
        payloads=list(facts(request,["sales.invoice.issued"],start,end).values_list("payload",flat=True))
        invoice_ids=[p.get("invoice_id") for p in payloads if p.get("invoice_id") is not None]
        voided=set(EventFact.objects.filter(
            company_id=request.user.company_id,
            event_type="sales.invoice.voided",
            payload__invoice_id__in=invoice_ids,
        ).values_list("payload__invoice_id",flat=True))
        products={}
        for p in payloads:
            if p.get("invoice_id") in voided:
                continue
            for item in p.get("items",[]):
                key=(item.get("product_id"),item.get("product_name"),item.get("sku"))
                current=products.setdefault(key,{"product_id":key[0],"product_name":key[1],"sku":key[2],"quantity_sold":Decimal("0"),"sales_total":Decimal("0")})
                current["quantity_sold"]+=Decimal(item.get("quantity","0"));current["sales_total"]+=Decimal(item.get("subtotal","0"))
        result=sorted(products.values(),key=lambda x:(-x["quantity_sold"],-x["sales_total"]))[:limit]
        return Response({"date_from":start,"date_to":end,"results":result,"projection":"eventually_consistent"})

class InventorySummaryView(ProtectedReport):
    required_permission="VIEW_STOCK"
    @extend_schema(summary="Stock movement summary for a date range",parameters=DATE_RANGE_PARAMETERS,responses={200:InventorySummaryResponseSerializer,400:REPORT_VALIDATION_ERROR})
    def get(self,request):
        start,end=date_range(request.query_params)
        qs=facts(request,[
            "inventory.stock_in.completed",
            "inventory.stock_out.completed",
            "inventory.stock_adjustment.completed",
            "inventory.stock_transfer.completed",
            "inventory.stock_count.completed",
        ],start,end)
        units_in=Decimal("0")
        units_out=Decimal("0")
        adjustment_net=Decimal("0")
        transfer_units=Decimal("0")
        count_variance_net=Decimal("0")
        products=set()
        for event_type,payload in qs.values_list("event_type","payload"):
            # Bulk operations carry an items array; single-item movements
            # carry product_id and quantity at the top level.
            items=payload.get("items") or [payload]
            for item in items:
                product_id=item.get("product_id")
                if product_id is not None:
                    products.add(product_id)
                if event_type=="inventory.stock_in.completed":
                    units_in+=Decimal(str(item.get("quantity","0")))
                elif event_type=="inventory.stock_out.completed":
                    units_out+=Decimal(str(item.get("quantity","0")))
                elif event_type=="inventory.stock_adjustment.completed":
                    adjustment_net+=Decimal(str(item.get("delta","0")))
                elif event_type=="inventory.stock_transfer.completed":
                    transfer_units+=Decimal(str(item.get("quantity","0")))
                elif event_type=="inventory.stock_count.completed":
                    count_variance_net+=(
                        Decimal(str(item.get("counted_quantity","0")))
                        - Decimal(str(item.get("system_quantity","0")))
                    )
        return Response({
            "date_from":start,
            "date_to":end,
            "units_received":units_in,
            "units_issued":units_out,
            "net_adjustment":adjustment_net,
            "transferred_units":transfer_units,
            "stock_count_variance_net":count_variance_net,
            "tracked_products":len(products),
            "projection":"eventually_consistent",
            "note":"Movement-based projection includes stock adjustments, transfers and physical-count variances; current stock balances and valuation are not yet represented.",
        })

class PurchasesSummaryView(ProtectedReport):
    required_permission = "VIEW_PURCHASES"

    @extend_schema(summary="Purchasing summary for a date range",parameters=DATE_RANGE_PARAMETERS,responses={200:PurchasesSummaryResponseSerializer,400:REPORT_VALIDATION_ERROR})
    def get(self, request):
        start, end = date_range(request.query_params)
        company_id = request.user.company_id
        period_facts = facts(
            request,
            [
                "purchases.order.submitted",
                "purchases.order.approved",
                "purchases.order.cancelled",
                "purchases.goods_receipt.completed",
                "purchases.supplier_return.requested",
            ],
            start,
            end,
        )

        # Cancellation is treated as current order state, even when it happened
        # after the selected reporting period, to avoid counting void orders.
        cancelled_ids = set(
            EventFact.objects.filter(
                company_id=company_id,
                event_type="purchases.order.cancelled",
            ).values_list("payload__order_id", flat=True)
        )
        submitted = list(
            period_facts.filter(event_type="purchases.order.submitted")
            .values_list("payload", flat=True)
        )
        approved_ids = set(
            period_facts.filter(event_type="purchases.order.approved")
            .values_list("payload__order_id", flat=True)
        )
        active_orders = [
            payload for payload in submitted
            if payload.get("order_id") not in cancelled_ids
        ]

        totals = {}
        for payload in active_orders:
            currency = payload.get("currency") or "UNKNOWN"
            bucket = totals.setdefault(
                currency,
                {"order_count": 0, "subtotal": Decimal("0"), "discount": Decimal("0"), "total": Decimal("0")},
            )
            bucket["order_count"] += 1
            bucket["subtotal"] += Decimal(str(payload.get("subtotal", "0")))
            bucket["discount"] += Decimal(str(payload.get("discount", "0")))
            bucket["total"] += Decimal(str(payload.get("total", "0")))

        receipt_count = period_facts.filter(
            event_type="purchases.goods_receipt.completed"
        ).count()
        return_count = period_facts.filter(
            event_type="purchases.supplier_return.requested"
        ).count()
        cancelled_count = period_facts.filter(
            event_type="purchases.order.cancelled"
        ).count()

        return Response({
            "date_from": start,
            "date_to": end,
            "order_count": len(active_orders),
            "approved_order_count": len(approved_ids - cancelled_ids),
            "cancelled_order_count": cancelled_count,
            "goods_receipt_count": receipt_count,
            "supplier_return_count": return_count,
            "ordered_totals_by_currency": [
                {"currency": currency, **values}
                for currency, values in sorted(totals.items())
            ],
            "projection": "eventually_consistent",
            "note": "Order totals reflect submitted orders not currently cancelled; receipts and returns are event counts.",
        })

class DashboardView(ProtectedReport):
    @extend_schema(summary="Dashboard combining the sales, inventory and purchases summaries",parameters=DATE_RANGE_PARAMETERS,responses={200:DashboardResponseSerializer,400:REPORT_VALIDATION_ERROR})
    def get(self,request):
        start,end=date_range(request.query_params)
        permissions=request.user.permissions
        sales=SalesOverviewView().get(request).data if "VIEW_INVOICES" in permissions else None
        purchases=PurchasesSummaryView().get(request).data if "VIEW_PURCHASES" in permissions else None
        inventory=InventorySummaryView().get(request).data if "VIEW_STOCK" in permissions else None
        return Response({"date_from":start,"date_to":end,"sales":sales,"inventory":inventory,"purchases":purchases,"projection":"eventually_consistent"})
