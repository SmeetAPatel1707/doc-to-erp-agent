from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Invoice, Product, PurchaseOrder, StockMovement, Supplier
from .serializers import (
    InvoiceSerializer, ProductSerializer, PurchaseOrderSerializer,
    StockMovementSerializer, SupplierSerializer,
)
from .services import ApprovalError, approve_invoice, reject_invoice


class SupplierViewSet(viewsets.ModelViewSet):
    queryset = Supplier.objects.all().order_by("name")
    serializer_class = SupplierSerializer


class ProductViewSet(viewsets.ModelViewSet):
    """/api/products/CTN-400/  -> look up by SKU."""
    queryset = Product.objects.all().order_by("sku")
    serializer_class = ProductSerializer
    lookup_field = "sku"


class PurchaseOrderViewSet(mixins.CreateModelMixin, mixins.ListModelMixin,
                           mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """/api/purchase-orders/PO-26001/  -> look up by PO number. ?supplier=<name> to filter."""
    serializer_class = PurchaseOrderSerializer
    lookup_field = "po_number"

    def get_queryset(self):
        qs = PurchaseOrder.objects.select_related("supplier").prefetch_related("lines__product").order_by("po_number")
        supplier = self.request.query_params.get("supplier")
        if supplier:
            qs = qs.filter(supplier__name__iexact=supplier)
        return qs


class InvoiceViewSet(mixins.CreateModelMixin, mixins.ListModelMixin,
                     mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Invoices are created by the agent, then approved or rejected. No free editing.

    ?status=pending_review  -> the review queue
    """
    serializer_class = InvoiceSerializer

    def get_queryset(self):
        qs = Invoice.objects.select_related("supplier", "purchase_order").prefetch_related("lines").order_by("-created_at")
        wanted = self.request.query_params.get("status")
        if wanted:
            qs = qs.filter(status=wanted)
        return qs

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        try:
            invoice = approve_invoice(self.get_object())
        except ApprovalError as e:
            return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(invoice).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        reason = request.data.get("reason", "").strip()
        if not reason:
            return Response({"detail": "A reason is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            invoice = reject_invoice(self.get_object(), reason)
        except ApprovalError as e:
            return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(invoice).data)


class StockMovementViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = StockMovement.objects.select_related("product").order_by("-created_at")
    serializer_class = StockMovementSerializer
