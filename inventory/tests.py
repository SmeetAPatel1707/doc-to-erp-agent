"""API tests for the inventory system.  Run:  python manage.py test inventory"""
from decimal import Decimal

from django.core.management import call_command
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Invoice, POLine, Product, PurchaseOrder, StockMovement, Supplier


class InventoryAPITests(APITestCase):
    def setUp(self):
        self.supplier = Supplier.objects.create(name="Coastline Packaging Pty Ltd", abn="51 824 753 556")
        Product.objects.create(sku="CTN-400", description="Shipping carton 400x300x300", unit_price="2.85")
        Product.objects.create(sku="TPE-48C", description="Packing tape 48mm clear (roll)", unit_price="1.95")
        resp = self.client.post("/api/purchase-orders/", {
            "po_number": "PO-1", "supplier": self.supplier.name, "order_date": "2026-10-01",
            "lines": [
                {"sku": "CTN-400", "quantity_ordered": 50, "unit_price": "2.85"},
                {"sku": "TPE-48C", "quantity_ordered": 10, "unit_price": "1.95"},
            ],
        }, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.data)

    def invoice_payload(self, number="INV-1", lines=None, po="PO-1"):
        lines = lines or [
            {"sku": "CTN-400", "description": "Carton", "quantity": 50, "unit_price": "2.85", "line_total": "142.50"},
            {"sku": "TPE-48C", "description": "Tape", "quantity": 10, "unit_price": "1.95", "line_total": "19.50"},
        ]
        subtotal = sum(Decimal(l["line_total"]) for l in lines)
        gst = (subtotal * Decimal("0.10")).quantize(Decimal("0.01"))
        return {
            "invoice_number": number, "supplier": self.supplier.name, "purchase_order": po,
            "invoice_date": "2026-10-08", "subtotal": str(subtotal), "gst": str(gst),
            "total": str(subtotal + gst), "lines": lines,
        }

    # ----- purchase orders -----

    def test_get_po_by_number(self):
        resp = self.client.get("/api/purchase-orders/PO-1/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data["lines"]), 2)
        self.assertEqual(resp.data["status"], "open")

    def test_po_with_unknown_sku_is_refused(self):
        resp = self.client.post("/api/purchase-orders/", {
            "po_number": "PO-2", "supplier": self.supplier.name, "order_date": "2026-10-01",
            "lines": [{"sku": "NOPE-1", "quantity_ordered": 1, "unit_price": "1.00"}],
        }, format="json")
        self.assertEqual(resp.status_code, 400)

    # ----- invoices -----

    def test_create_invoice_links_products(self):
        resp = self.client.post("/api/invoices/", self.invoice_payload(), format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(resp.data["status"], "pending_review")
        self.assertTrue(all(l["product"] is not None for l in resp.data["lines"]))

    def test_bad_maths_is_refused(self):
        payload = self.invoice_payload()
        payload["total"] = "999.99"
        resp = self.client.post("/api/invoices/", payload, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_duplicate_invoice_is_refused(self):
        self.client.post("/api/invoices/", self.invoice_payload(), format="json")
        resp = self.client.post("/api/invoices/", self.invoice_payload(), format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Invoice.objects.count(), 1)

    def test_review_queue_filter(self):
        self.client.post("/api/invoices/", self.invoice_payload(), format="json")
        resp = self.client.get("/api/invoices/?status=pending_review")
        self.assertEqual(resp.data["count"], 1)

    # ----- approval -----

    def test_approve_adds_stock_and_updates_po(self):
        inv_id = self.client.post("/api/invoices/", self.invoice_payload(), format="json").data["id"]
        resp = self.client.post(f"/api/invoices/{inv_id}/approve/")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(Product.objects.get(sku="CTN-400").stock_on_hand, 50)
        self.assertEqual(StockMovement.objects.count(), 2)
        self.assertEqual(PurchaseOrder.objects.get(po_number="PO-1").status, "received")

    def test_partial_delivery_marks_po_partial(self):
        lines = [{"sku": "CTN-400", "description": "Carton", "quantity": 20, "unit_price": "2.85", "line_total": "57.00"}]
        inv_id = self.client.post("/api/invoices/", self.invoice_payload(lines=lines), format="json").data["id"]
        self.client.post(f"/api/invoices/{inv_id}/approve/")
        self.assertEqual(PurchaseOrder.objects.get(po_number="PO-1").status, "partially_received")
        self.assertEqual(POLine.objects.get(product__sku="CTN-400").quantity_received, 20)

    def test_approving_twice_is_refused(self):
        inv_id = self.client.post("/api/invoices/", self.invoice_payload(), format="json").data["id"]
        self.client.post(f"/api/invoices/{inv_id}/approve/")
        resp = self.client.post(f"/api/invoices/{inv_id}/approve/")
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(Product.objects.get(sku="CTN-400").stock_on_hand, 50)   # not 100

    def test_unknown_sku_blocks_approval(self):
        lines = [{"sku": "MYSTERY-9", "description": "?", "quantity": 1, "unit_price": "5.00", "line_total": "5.00"}]
        inv_id = self.client.post("/api/invoices/", self.invoice_payload(lines=lines), format="json").data["id"]
        resp = self.client.post(f"/api/invoices/{inv_id}/approve/")
        self.assertEqual(resp.status_code, 409)
        self.assertIn("MYSTERY-9", resp.data["detail"])

    def test_reject_needs_a_reason(self):
        inv_id = self.client.post("/api/invoices/", self.invoice_payload(), format="json").data["id"]
        self.assertEqual(self.client.post(f"/api/invoices/{inv_id}/reject/", {}).status_code, 400)
        resp = self.client.post(f"/api/invoices/{inv_id}/reject/", {"reason": "Price too high"}, format="json")
        self.assertEqual(resp.data["status"], "rejected")


class LoadCommandTests(APITestCase):
    def test_load_purchase_orders_is_repeatable(self):
        call_command("load_purchase_orders", verbosity=0)
        first = PurchaseOrder.objects.count()
        call_command("load_purchase_orders", verbosity=0)   # second run must not duplicate
        self.assertGreater(first, 0)
        self.assertEqual(PurchaseOrder.objects.count(), first)
