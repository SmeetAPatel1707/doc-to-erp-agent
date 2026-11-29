from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("suppliers", views.SupplierViewSet)
router.register("products", views.ProductViewSet)
router.register("purchase-orders", views.PurchaseOrderViewSet, basename="purchaseorder")
router.register("invoices", views.InvoiceViewSet, basename="invoice")
router.register("stock-movements", views.StockMovementViewSet)

urlpatterns = router.urls
