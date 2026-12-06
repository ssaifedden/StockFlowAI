from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.dateparse import parse_date
from django.db.models import F

from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError as DRFValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view

from stockflow_common.permissions import RolePermissionRequiredMixin
from .models import Warehouse, StockBalance, StockMovement, StockCount, StockOperation
from .serializers import (
    WarehouseSerializer,
    StockBalanceSerializer,
    StockMovementSerializer,
    StockOutSerializer,
    StockAdjustmentSerializer,
    StockOutManySerializer,
    StockInSerializer,
    StockCountCreateSerializer,
    StockCountSerializer,
    StockCountCreateResponseSerializer,
    StockOutManyResponseSerializer,
    StockTransferCreateResponseSerializer,
    StockTransferCreateSerializer,
    StockTransferSerializer,
)
from .services import stock_in, stock_out, stock_adjustment, stock_out_many, stock_in_many, complete_stock_count



class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    def get(self, request):
        return Response({"service": "inventory-service", "status": "ok"})



WAREHOUSE_ID_PARAM = OpenApiParameter("warehouse_id", OpenApiTypes.INT, description="Only this warehouse.")
PRODUCT_ID_PARAM = OpenApiParameter("product_id", OpenApiTypes.INT, description="Only this product.")


def _positive_int_filter(query_params, name):
    raw_value = query_params.get(name)
    if raw_value in (None, ""):
        return None
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        raise DRFValidationError({name: "A valid integer is required."})
    if value < 1:
        raise DRFValidationError({name: "Value must be greater than zero."})
    return value


def _date_filter(query_params, name):
    raw_value = query_params.get(name)
    if raw_value in (None, ""):
        return None
    value = parse_date(raw_value)
    if value is None:
        raise DRFValidationError({name: "Use the YYYY-MM-DD date format."})
    return value


@extend_schema_view(
    get=extend_schema(summary="List active warehouses"),
    post=extend_schema(summary="Create a warehouse"),
)
class WarehouseListCreateAPIView(RolePermissionRequiredMixin, generics.ListCreateAPIView):
    serializer_class = WarehouseSerializer
    permission_map = {
        "read": "VIEW_STOCK",
        "write": "MANAGE_WAREHOUSES",
    }

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        return context

    def get_queryset(self):
        return Warehouse.objects.filter(
            company_id=self.request.user.company_id,
            is_active=True,
        )

    def perform_create(self, serializer):
        serializer.save(company_id=self.request.user.company_id)


@extend_schema_view(
    get=extend_schema(summary="Get a warehouse"),
    put=extend_schema(summary="Replace a warehouse"),
    patch=extend_schema(summary="Update a warehouse"),
    delete=extend_schema(summary="Deactivate a warehouse"),
)
class WarehouseDetailAPIView(RolePermissionRequiredMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = WarehouseSerializer
    permission_map = {
        "read": "VIEW_STOCK",
        "write": "MANAGE_WAREHOUSES",
    }

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        return context

    def get_queryset(self):
        return Warehouse.objects.filter(
            company_id=self.request.user.company_id,
            is_active=True,
        )

    def perform_destroy(self, instance):
        # Preserve warehouse history and stock references; deactivate instead
        # of deleting a warehouse that may have historical movements.
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])


@extend_schema_view(get=extend_schema(
    summary="List stock balances",
    parameters=[WAREHOUSE_ID_PARAM, PRODUCT_ID_PARAM],
))
class StockBalanceListAPIView(RolePermissionRequiredMixin, generics.ListAPIView):
    serializer_class = StockBalanceSerializer
    permission_map = {"read": "VIEW_STOCK"}

    def get_queryset(self):
        company_id = self.request.user.company_id
        queryset = (
            StockBalance.objects
            .filter(
                company_id=company_id,
                warehouse__company_id=company_id,
            )
            .select_related("warehouse")
        )
        warehouse_id = _positive_int_filter(self.request.query_params, "warehouse_id")
        product_id = _positive_int_filter(self.request.query_params, "product_id")
        if warehouse_id is not None:
            queryset = queryset.filter(warehouse_id=warehouse_id)
        if product_id is not None:
            queryset = queryset.filter(product_id=product_id)
        return queryset


@extend_schema_view(get=extend_schema(
    summary="List stock movements",
    parameters=[
        WAREHOUSE_ID_PARAM,
        PRODUCT_ID_PARAM,
        OpenApiParameter("date_from", OpenApiTypes.DATE, description="Created on or after this date (YYYY-MM-DD)."),
        OpenApiParameter("date_to", OpenApiTypes.DATE, description="Created on or before this date (YYYY-MM-DD)."),
    ],
))
class StockMovementListAPIView(RolePermissionRequiredMixin, generics.ListAPIView):
    serializer_class = StockMovementSerializer
    permission_map = {"read": "VIEW_STOCK"}

    def get_queryset(self):
        company_id = self.request.user.company_id
        queryset = StockMovement.objects.filter(
            company_id=company_id,
            warehouse__company_id=company_id,
        ).select_related("warehouse")
        warehouse_id = _positive_int_filter(self.request.query_params, "warehouse_id")
        product_id = _positive_int_filter(self.request.query_params, "product_id")
        date_from = _date_filter(self.request.query_params, "date_from")
        date_to = _date_filter(self.request.query_params, "date_to")
        if date_from and date_to and date_from > date_to:
            raise DRFValidationError({"date_to": "Must be on or after date_from."})
        if warehouse_id is not None:
            queryset = queryset.filter(warehouse_id=warehouse_id)
        if product_id is not None:
            queryset = queryset.filter(product_id=product_id)
        if date_from:
            queryset = queryset.filter(created_at__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(created_at__date__lte=date_to)
        return queryset


class StockInAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "MANAGE_STOCK"}

    @extend_schema(summary="Receive stock into a warehouse", request=StockInSerializer, responses={201: StockMovementSerializer})
    def post(self, request):
        serializer = StockInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated_data = serializer.validated_data
        validated_data["company_id"] = request.user.company_id
        validated_data["created_by"] = request.user.id
        try:
            movement = stock_in(**validated_data)
        except DjangoValidationError as error:
            raise DRFValidationError({"detail": error.messages})
        return Response(
            StockMovementSerializer(movement).data,
            status=status.HTTP_201_CREATED,
        )


class StockOutAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "MANAGE_STOCK"}

    @extend_schema(summary="Issue stock from a warehouse", request=StockOutSerializer, responses={201: StockMovementSerializer})
    def post(self, request):
        serializer = StockOutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated_data = serializer.validated_data
        validated_data["company_id"] = request.user.company_id
        validated_data["created_by"] = request.user.id
        try:
            movement = stock_out(**validated_data)
        except DjangoValidationError as error:
            raise DRFValidationError({"detail": error.messages})
        return Response(
            StockMovementSerializer(movement).data,
            status=status.HTTP_201_CREATED,
        )


class StockAdjustmentAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "MANAGE_STOCK"}

    @extend_schema(summary="Set a product's stock to a counted quantity", request=StockAdjustmentSerializer, responses={201: StockMovementSerializer})
    def post(self, request):
        serializer = StockAdjustmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated_data = serializer.validated_data
        validated_data["company_id"] = request.user.company_id
        validated_data["created_by"] = request.user.id
        try:
            movement = stock_adjustment(**validated_data)
        except DjangoValidationError as error:
            raise DRFValidationError({"detail": error.messages})
        return Response(
            StockMovementSerializer(movement).data,
            status=status.HTTP_201_CREATED,
        )


class StockOutManyAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "MANAGE_STOCK"}

    @extend_schema(
        summary="Issue several products from a warehouse in one operation",
        description="Idempotent on idempotency_key: 201 when created, 200 on replay.",
        request=StockOutManySerializer,
        responses={201: StockOutManyResponseSerializer, 200: StockOutManyResponseSerializer},
    )
    def post(self, request):
        serializer = StockOutManySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated_data = serializer.validated_data
        try:
            operation, movements, created = stock_out_many(
                company_id=request.user.company_id,
                warehouse_id=validated_data["warehouse_id"],
                items=validated_data["items"],
                idempotency_key=validated_data["idempotency_key"],
                created_by=request.user.id,
                reference=validated_data.get("reference", ""),
                notes=validated_data.get("notes", ""),
            )
        except DjangoValidationError as error:
            raise DRFValidationError({"detail": error.messages})

        response_serializer = StockMovementSerializer(movements, many=True)
        return Response(
            {
                "operation_id": operation.id,
                "idempotency_key": operation.idempotency_key,
                "created": created,
                "movements": response_serializer.data,
            },
            status=(
                status.HTTP_201_CREATED
                if created
                else status.HTTP_200_OK
            ),
        )



@extend_schema_view(
    get=extend_schema(summary="List stock transfers"),
    post=extend_schema(
        summary="Transfer stock between warehouses",
        description="Idempotent on idempotency_key: 201 when created, 200 on replay.",
        request=StockTransferCreateSerializer,
        responses={201: StockTransferCreateResponseSerializer, 200: StockTransferCreateResponseSerializer},
    ),
)
class StockTransferListCreateAPIView(RolePermissionRequiredMixin, generics.ListCreateAPIView):
    from .models import StockTransfer
    from .serializers import StockTransferCreateSerializer, StockTransferSerializer
    serializer_class = StockTransferSerializer
    permission_map = {"read": "VIEW_STOCK", "write": "MANAGE_STOCK"}

    def get_queryset(self):
        return (
            self.StockTransfer.objects
            .filter(
                company_id=self.request.user.company_id,
                source_warehouse__company_id=self.request.user.company_id,
                destination_warehouse__company_id=self.request.user.company_id,
            )
            .select_related("source_warehouse", "destination_warehouse")
            .prefetch_related("items")
        )

    def create(self, request, *args, **kwargs):
        from .services import transfer_stock
        serializer = self.StockTransferCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            transfer, created = transfer_stock(
                company_id=request.user.company_id,
                source_warehouse_id=data["source_warehouse_id"],
                destination_warehouse_id=data["destination_warehouse_id"],
                items=data["items"],
                idempotency_key=data["idempotency_key"],
                created_by=request.user.id,
                reference=data.get("reference", ""),
                notes=data.get("notes", ""),
            )
        except DjangoValidationError as error:
            raise DRFValidationError({"detail": error.messages})
        transfer = self.get_queryset().get(pk=transfer.pk)
        return Response(
            {"created": created, "transfer": self.StockTransferSerializer(transfer).data},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


@extend_schema_view(get=extend_schema(
    summary="List balances at or below their minimum stock",
    parameters=[WAREHOUSE_ID_PARAM],
))
class LowStockListAPIView(RolePermissionRequiredMixin, generics.ListAPIView):
    serializer_class = StockBalanceSerializer
    permission_map = {"read": "VIEW_STOCK"}

    def get_queryset(self):
        company_id = self.request.user.company_id
        queryset = StockBalance.objects.filter(
            company_id=company_id,
            warehouse__company_id=company_id,
            warehouse__is_active=True,
            minimum_stock__gt=0,
            quantity__lte=F("minimum_stock"),
        ).select_related("warehouse")
        warehouse_id = _positive_int_filter(self.request.query_params, "warehouse_id")
        if warehouse_id is not None:
            queryset = queryset.filter(warehouse_id=warehouse_id)
        return queryset


@extend_schema_view(
    get=extend_schema(summary="List stock counts"),
    post=extend_schema(
        summary="Record a completed stock count",
        description="Posts adjustments for variances. Idempotent on idempotency_key: 201 when created, 200 on replay.",
        request=StockCountCreateSerializer,
        responses={201: StockCountCreateResponseSerializer, 200: StockCountCreateResponseSerializer},
    ),
)
class StockCountListCreateAPIView(RolePermissionRequiredMixin, generics.ListCreateAPIView):
    permission_map = {"read": "VIEW_STOCK", "write": "MANAGE_STOCK"}
    serializer_class = StockCountSerializer

    def get_queryset(self):
        return StockCount.objects.filter(
            company_id=self.request.user.company_id,
            warehouse__company_id=self.request.user.company_id,
        ).select_related("warehouse").prefetch_related("items")

    def create(self, request, *args, **kwargs):
        serializer = StockCountCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            count, created = complete_stock_count(
                company_id=request.user.company_id,
                warehouse_id=data["warehouse_id"],
                items=data["items"],
                idempotency_key=data["idempotency_key"],
                created_by=request.user.id,
                reference=data.get("reference", ""),
                notes=data.get("notes", ""),
            )
        except DjangoValidationError as error:
            raise DRFValidationError({"detail": error.messages})
        count = self.get_queryset().get(pk=count.pk)
        return Response(
            {"created": created, "stock_count": StockCountSerializer(count).data},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )



class InternalInventoryAPIView(APIView):
    """Private machine-to-machine stock contract for trusted domain services."""
    authentication_classes = []
    permission_classes = [AllowAny]

    @staticmethod
    def _authorize(request):
        import hmac
        from django.conf import settings
        supplied=request.headers.get("X-Service-Token","")
        expected=settings.AUTH_SERVICE_SHARED_SECRET
        if not expected or not supplied or not hmac.compare_digest(supplied,expected):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Invalid service credentials.")

    def post(self,request,action):
        self._authorize(request)
        from rest_framework.exceptions import ValidationError
        data=request.data
        try: company_id=int(data.get("company_id"))
        except (TypeError,ValueError): raise ValidationError({"company_id":"A valid company ID is required."})
        if action=="default-warehouse":
            warehouse=Warehouse.objects.filter(company_id=company_id,is_default=True,is_active=True).first()
            return Response({"warehouse_id":warehouse.pk if warehouse else None})
        if action=="stock-operation":
            key=str(data.get("idempotency_key","")).strip()
            operation=StockOperation.objects.filter(company_id=company_id,idempotency_key=key).first()
            if operation is None: return Response({"found":False})
            movement=operation.movements.order_by("id").first()
            return Response({"found":True,"operation_id":operation.pk,"warehouse_id":movement.warehouse_id if movement else None})
        if action=="stock-many":
            direction=data.get("direction")
            if direction not in ("IN","OUT"): raise ValidationError({"direction":"Direction must be IN or OUT."})
            try:
                operation,movements,created=(stock_out_many if direction=="OUT" else stock_in_many)(
                    company_id=company_id,warehouse_id=data.get("warehouse_id"),items=data.get("items"),
                    idempotency_key=data.get("idempotency_key"),created_by=data.get("created_by"),
                    reference=str(data.get("reference",""))[:100],notes=str(data.get("notes","")),
                    **({"allow_inactive_products":bool(data.get("allow_inactive_products",False))} if direction=="IN" else {})
                )
            except DjangoValidationError as exc:
                raise ValidationError({"detail":exc.messages})
            return Response({"operation_id":operation.pk,"warehouse_id":data.get("warehouse_id"),"idempotency_key":operation.idempotency_key,"created":created,"movements":[{"id":m.pk,"product_id":m.product_id,"quantity":m.quantity,"movement_type":m.movement_type} for m in movements]},status=201 if created else 200)
        raise ValidationError({"action":"Unknown internal inventory action."})



# --- Alerts (contract: docs/ALERTS_API.md) ----------------------------------------------
from stockflow_common.alerts import (  # noqa: E402
    AlertsResponseSerializer, alert, alerts_response, company_id_param, require_service_token,
)


def inventory_alerts(company_id):
    """Balances at or below their minimum in active warehouses (minimum 0 means "not tracked")."""
    balances = StockBalance.objects.filter(
        company_id=company_id,
        warehouse__company_id=company_id,
        warehouse__is_active=True,
        minimum_stock__gt=0,
        quantity__lte=F("minimum_stock"),
    ).select_related("warehouse").order_by("updated_at")[:500]
    found = []
    for balance in balances:
        out = balance.quantity <= 0
        found.append(alert(
            f"stock-{balance.pk}",
            "OUT_OF_STOCK" if out else "LOW_STOCK",
            "HIGH" if out else "MEDIUM",
            balance.updated_at,
            "/inventory",
            {
                "balance_id": balance.pk,
                "product_id": balance.product_id,
                "warehouse_id": balance.warehouse_id,
                "warehouse_name": balance.warehouse.name,
                "quantity": str(balance.quantity),
                "minimum_stock": str(balance.minimum_stock),
            },
        ))
    return found


class InventoryAlertsAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_STOCK"}

    @extend_schema(summary="Stock alerts for the signed-in company", responses=AlertsResponseSerializer)
    def get(self, request):
        return alerts_response("inventory", inventory_alerts(request.user.company_id))


class InternalInventoryAlertsAPIView(APIView):
    """Same alerts for the e-mail digest (service token, company in the query)."""
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(exclude=True)
    def get(self, request):
        require_service_token(request)
        return alerts_response("inventory", inventory_alerts(company_id_param(request)))
