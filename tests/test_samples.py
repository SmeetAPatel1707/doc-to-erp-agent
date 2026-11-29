"""Check that every generated label fits our schemas and that the maths adds up."""
import json
from pathlib import Path

import pytest

from extraction.schemas import Invoice, PackingList, PurchaseOrder

DATA = Path(__file__).resolve().parents[1] / "data"
LABELS = sorted((DATA / "labels").glob("*.json"))


@pytest.mark.skipif(not LABELS, reason="run scripts/generate_samples.py first")
@pytest.mark.parametrize("path", LABELS, ids=lambda p: p.stem)
def test_label_matches_schema(path):
    label = json.loads(path.read_text())
    Invoice(**label["invoice"])          # also checks subtotal + GST = total
    PackingList(**label["packing_list"])


def test_purchase_orders_load():
    pos = json.loads((DATA / "purchase_orders.json").read_text())
    for po in pos:
        PurchaseOrder(**po)


def test_bad_invoice_maths_is_caught():
    with pytest.raises(ValueError):
        Invoice(invoice_number="X", invoice_date="2026-10-01", supplier_name="S",
                lines=[{"description": "a", "quantity": 1, "unit_price": "10", "line_total": "10"}],
                subtotal="10", gst="1", total="99")
