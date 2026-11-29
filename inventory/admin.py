from django.contrib import admin

from .models import Invoice, InvoiceLine, POLine, Product, PurchaseOrder, StockMovement, Supplier


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ["name", "abn"]
    search_fields = ["name", "abn"]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["sku", "description", "unit_price", "stock_on_hand"]
    search_fields = ["sku", "description"]


class POLineInline(admin.TabularInline):
    model = POLine
    extra = 0


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = ["po_number", "supplier", "order_date", "status"]
    list_filter = ["status", "supplier"]
    search_fields = ["po_number"]
    inlines = [POLineInline]


class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ["invoice_number", "supplier", "purchase_order", "total", "status", "created_at"]
    list_filter = ["status", "supplier"]
    search_fields = ["invoice_number"]
    inlines = [InvoiceLineInline]


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ["product", "quantity", "reason", "reference", "created_at"]
    list_filter = ["reason"]
