"""
Business rules live here, not in the views, so the agent (week 5) can call them directly too.
"""
from django.db import transaction
from django.db.models import F

from .models import Invoice, POLine, Product, PurchaseOrder, StockMovement


class ApprovalError(Exception):
    pass


@transaction.atomic
def approve_invoice(invoice: Invoice) -> Invoice:
    """Approve an invoice: add stock, record movements, update the PO.

    Everything happens in one transaction, so it all works or nothing changes.
    """
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if invoice.status == Invoice.Status.APPROVED:
        raise ApprovalError("Invoice is already approved.")
    if invoice.status == Invoice.Status.REJECTED:
        raise ApprovalError("Invoice was rejected and cannot be approved.")

    unknown = [l.sku or l.description for l in invoice.lines.all() if l.product_id is None]
    if unknown:
        raise ApprovalError(f"Lines with unknown products: {', '.join(unknown)}")

    for line in invoice.lines.all():
        Product.objects.filter(pk=line.product_id).update(stock_on_hand=F("stock_on_hand") + line.quantity)
        StockMovement.objects.create(
            product_id=line.product_id,
            quantity=line.quantity,
            reason=StockMovement.Reason.RECEIPT,
            reference=invoice.invoice_number,
        )
        if invoice.purchase_order_id:
            POLine.objects.filter(
                purchase_order_id=invoice.purchase_order_id, product_id=line.product_id
            ).update(quantity_received=F("quantity_received") + line.quantity)

    if invoice.purchase_order_id:
        _refresh_po_status(invoice.purchase_order)

    invoice.status = Invoice.Status.APPROVED
    invoice.review_reason = ""
    invoice.save(update_fields=["status", "review_reason"])
    return invoice


def reject_invoice(invoice: Invoice, reason: str) -> Invoice:
    if invoice.status == Invoice.Status.APPROVED:
        raise ApprovalError("Invoice is already approved and cannot be rejected.")
    invoice.status = Invoice.Status.REJECTED
    invoice.review_reason = reason
    invoice.save(update_fields=["status", "review_reason"])
    return invoice


def _refresh_po_status(po: PurchaseOrder) -> None:
    lines = list(po.lines.all())
    if all(l.quantity_received >= l.quantity_ordered for l in lines):
        po.status = PurchaseOrder.Status.RECEIVED
    elif any(l.quantity_received > 0 for l in lines):
        po.status = PurchaseOrder.Status.PARTIAL
    else:
        po.status = PurchaseOrder.Status.OPEN
    po.save(update_fields=["status"])
