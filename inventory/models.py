"""
Database tables for the small inventory system (our pretend ERP).

Flow:  PurchaseOrder (what we ordered)
         -> Invoice (what the supplier billed, created by the agent)
         -> approve()  -> StockMovement + stock_on_hand goes up
"""
from django.db import models


class Supplier(models.Model):
    name = models.CharField(max_length=200, unique=True)
    abn = models.CharField(max_length=20, unique=True, null=True, blank=True)

    def __str__(self):
        return self.name


class Product(models.Model):
    sku = models.CharField(max_length=50, unique=True)
    description = models.CharField(max_length=300)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    stock_on_hand = models.IntegerField(default=0)

    def __str__(self):
        return f"{self.sku} - {self.description}"


class PurchaseOrder(models.Model):
    class Status(models.TextChoices):
        OPEN = "open"
        PARTIAL = "partially_received"
        RECEIVED = "received"

    po_number = models.CharField(max_length=50, unique=True)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchase_orders")
    order_date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)

    def __str__(self):
        return self.po_number


class POLine(models.Model):
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity_ordered = models.PositiveIntegerField()
    quantity_received = models.PositiveIntegerField(default=0)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["purchase_order", "product"], name="one_line_per_product_per_po"),
        ]

    def __str__(self):
        return f"{self.purchase_order} / {self.product.sku}"


class Invoice(models.Model):
    class Status(models.TextChoices):
        PENDING_REVIEW = "pending_review"
        APPROVED = "approved"
        REJECTED = "rejected"

    invoice_number = models.CharField(max_length=50)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="invoices")
    purchase_order = models.ForeignKey(
        PurchaseOrder, on_delete=models.PROTECT, null=True, blank=True, related_name="invoices"
    )
    invoice_date = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="AUD")
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    gst = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_REVIEW)
    review_reason = models.TextField(blank=True)   # why the agent sent it to a person
    source_file = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # Same supplier can't send the same invoice number twice -> stops double entry.
            models.UniqueConstraint(fields=["supplier", "invoice_number"], name="no_duplicate_invoices"),
        ]

    def __str__(self):
        return f"{self.invoice_number} ({self.supplier})"


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, null=True, blank=True)  # null = unknown SKU
    sku = models.CharField(max_length=50, blank=True)
    description = models.CharField(max_length=300)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f"{self.invoice.invoice_number} / {self.sku or self.description}"


class StockMovement(models.Model):
    class Reason(models.TextChoices):
        RECEIPT = "receipt"
        ADJUSTMENT = "adjustment"

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="movements")
    quantity = models.IntegerField()   # + in, - out
    reason = models.CharField(max_length=20, choices=Reason.choices)
    reference = models.CharField(max_length=100, blank=True)   # e.g. invoice number
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.product.sku} {self.quantity:+d} ({self.reason})"
