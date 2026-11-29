from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from .models import Invoice, InvoiceLine, POLine, Product, PurchaseOrder, StockMovement, Supplier


TOLERANCE = Decimal("0.02")


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "abn"]


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "sku", "description", "unit_price", "stock_on_hand"]
        read_only_fields = ["stock_on_hand"]   # only changes through stock movements


# ---------- Purchase orders ----------

class POLineSerializer(serializers.ModelSerializer):
    sku = serializers.SlugRelatedField(source="product", slug_field="sku", queryset=Product.objects.all())
    description = serializers.CharField(source="product.description", read_only=True)

    class Meta:
        model = POLine
        fields = ["sku", "description", "quantity_ordered", "quantity_received", "unit_price"]
        read_only_fields = ["quantity_received"]


class PurchaseOrderSerializer(serializers.ModelSerializer):
    supplier = serializers.SlugRelatedField(slug_field="name", queryset=Supplier.objects.all())
    lines = POLineSerializer(many=True)

    class Meta:
        model = PurchaseOrder
        fields = ["id", "po_number", "supplier", "order_date", "status", "lines"]
        read_only_fields = ["status"]

    def validate_lines(self, lines):
        if not lines:
            raise serializers.ValidationError("A purchase order needs at least one line.")
        return lines

    @transaction.atomic
    def create(self, validated_data):
        lines = validated_data.pop("lines")
        po = PurchaseOrder.objects.create(**validated_data)
        for line in lines:
            POLine.objects.create(purchase_order=po, **line)
        return po


# ---------- Invoices ----------

class InvoiceLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceLine
        fields = ["sku", "description", "quantity", "unit_price", "line_total", "product"]
        read_only_fields = ["product"]   # linked automatically from the SKU


class InvoiceSerializer(serializers.ModelSerializer):
    supplier = serializers.SlugRelatedField(slug_field="name", queryset=Supplier.objects.all())
    purchase_order = serializers.SlugRelatedField(
        slug_field="po_number", queryset=PurchaseOrder.objects.all(), required=False, allow_null=True
    )
    lines = InvoiceLineSerializer(many=True)

    class Meta:
        model = Invoice
        fields = [
            "id", "invoice_number", "supplier", "purchase_order", "invoice_date", "due_date",
            "currency", "subtotal", "gst", "total", "status", "review_reason", "source_file",
            "created_at", "lines",
        ]
        read_only_fields = ["status", "created_at"]

    def validate(self, data):
        if Invoice.objects.filter(supplier=data["supplier"], invoice_number=data["invoice_number"]).exists():
            raise serializers.ValidationError(
                f"Invoice {data['invoice_number']} from {data['supplier']} is already in the system."
            )
        # Same rule as the extraction schema: the numbers must add up.
        lines_sum = sum((l["line_total"] for l in data.get("lines", [])), Decimal("0"))
        if abs(lines_sum - data["subtotal"]) > TOLERANCE:
            raise serializers.ValidationError(f"Line totals ({lines_sum}) do not match subtotal ({data['subtotal']}).")
        if abs(data["subtotal"] + data["gst"] - data["total"]) > TOLERANCE:
            raise serializers.ValidationError("Subtotal + GST does not match total.")
        return data

    @transaction.atomic
    def create(self, validated_data):
        lines = validated_data.pop("lines")
        invoice = Invoice.objects.create(**validated_data)
        products = {p.sku: p for p in Product.objects.filter(sku__in=[l.get("sku") for l in lines])}
        for line in lines:
            InvoiceLine.objects.create(invoice=invoice, product=products.get(line.get("sku")), **line)
        return invoice


class StockMovementSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="product.sku", read_only=True)

    class Meta:
        model = StockMovement
        fields = ["id", "sku", "quantity", "reason", "reference", "created_at"]
