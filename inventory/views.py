from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError as DRFValidationError

from .models import Warehouse, StockBalance, StockMovement

from .serializers import (
    WarehouseSerializer,
    StockBalanceSerializer,
    StockMovementSerializer,
    StockOutSerializer,
    StockAdjustmentSerializer,
    StockOutManySerializer,
    StockInSerializer
)

from .services import (
    stock_in,
    stock_out,
    stock_adjustment,
    stock_out_many
)

class WarehouseListCreateAPIView(generics.ListCreateAPIView):

    serializer_class = WarehouseSerializer

    def get_queryset(self):
        company_id = self.request.user.company_id

        return Warehouse.objects.using('inventory').filter(
            company_id=company_id,
            is_active=True
        )

    def perform_create(self, serializer):
        serializer.save(
            company_id=self.request.user.company_id
        )

class StockBalanceListAPIView(generics.ListAPIView):

    serializer_class = StockBalanceSerializer

    def get_queryset(self):
        company_id = self.request.user.company_id

        queryset = (
            StockBalance.objects.using('inventory')
            .filter(
                company_id=company_id,
                warehouse__company_id=company_id,
            )
            .select_related('warehouse')
        )

        warehouse_id = self.request.query_params.get('warehouse_id')

        if warehouse_id:
            queryset = queryset.filter(warehouse_id=warehouse_id)

        product_id = self.request.query_params.get('product_id')

        if product_id:
            queryset = queryset.filter(product_id=product_id)

        return queryset

class StockMovementListAPIView(generics.ListAPIView):

    serializer_class = StockMovementSerializer

    def get_queryset(self):
        company_id = self.request.user.company_id

        queryset = StockMovement.objects.using('inventory').filter(
            company_id=company_id,
            warehouse__company_id=company_id,
        ).select_related('warehouse')

        warehouse_id = self.request.query_params.get('warehouse_id')

        if warehouse_id:
            queryset = queryset.filter(warehouse_id=warehouse_id)

        product_id = self.request.query_params.get('product_id')

        if product_id:
            queryset = queryset.filter(product_id=product_id)

        return queryset



class StockInAPIView(APIView):

    def post(self, request):

        serializer = StockInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated_data = serializer.validated_data

        validated_data['company_id'] = request.user.company_id
        validated_data['created_by'] = request.user.id

        try:
            movement = stock_in(**validated_data)

        except DjangoValidationError as error:
            raise DRFValidationError({
                'detail': error.messages
            })

        response_serializer = StockMovementSerializer(movement)

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED
        )


class StockOutAPIView(APIView):

    def post(self, request):

        serializer = StockOutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated_data = serializer.validated_data

        validated_data['company_id'] = request.user.company_id
        validated_data['created_by'] = request.user.id

        try:
            movement = stock_out(**validated_data)

        except DjangoValidationError as error:
            raise DRFValidationError({
                'detail': error.messages
            })

        response_serializer = StockMovementSerializer(movement)

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED
        )

class StockAdjustmentAPIView(APIView):

    def post(self, request):

        serializer = StockAdjustmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated_data = serializer.validated_data

        validated_data['company_id'] = request.user.company_id
        validated_data['created_by'] = request.user.id

        try:
            movement = stock_adjustment(**validated_data)

        except DjangoValidationError as error:
            raise DRFValidationError({
                'detail': error.messages
            })

        response_serializer = StockMovementSerializer(movement)

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED
        )


class StockOutManyAPIView(APIView):

    def post(self, request):

        serializer = StockOutManySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated_data = serializer.validated_data

        try:
            operation, movements, created = stock_out_many(
                company_id=request.user.company_id,
                warehouse_id=validated_data['warehouse_id'],
                items=validated_data['items'],
                idempotency_key=validated_data['idempotency_key'],
                created_by=request.user.id,
                reference=validated_data.get('reference', ''),
                notes=validated_data.get('notes', '')
            )

        except DjangoValidationError as error:
            raise DRFValidationError({
                'detail': error.messages
            })

        response_serializer = StockMovementSerializer(
            movements,
            many=True
        )

        return Response(
            {
                'operation_id': operation.id,
                'idempotency_key': operation.idempotency_key,
                'created': created,
                'movements': response_serializer.data
            },
            status=(
                status.HTTP_201_CREATED
                if created
                else status.HTTP_200_OK
            )
        )