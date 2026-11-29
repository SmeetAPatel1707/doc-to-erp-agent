"""
Data shapes for every document the agent handles.

The LLM must return data in exactly these shapes. Pydantic checks types,
so a bad answer from the model fails loudly instead of slipping into the ERP.
"""
from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, model_validator

MONEY_TOLERANCE = Decimal("0.02")  # allow 2 cents for rounding


# ---------- Purchase order (lives in our own inventory system) ----------

class POLine(BaseModel):
    sku: str
    description: str
    quantity_ordered: int = Field(gt=0)
    unit_price: Decimal = Field(gt=0)


class PurchaseOrder(BaseModel):
    po_number: str
    order_date: date
    supplier_name: str
    supplier_abn: str
    lines: list[POLine]

    @property
    def total(self) -> Decimal:
        return sum((l.quantity_ordered * l.unit_price for l in self.lines), Decimal("0"))


# ---------- Supplier invoice (what we extract from a PDF) ----------

class InvoiceLine(BaseModel):
    sku: Optional[str] = None          # some suppliers leave it out
    description: str
    quantity: int = Field(gt=0)
    unit_price: Decimal = Field(gt=0)
    line_total: Decimal


class Invoice(BaseModel):
    invoice_number: str
    invoice_date: date
    due_date: Optional[date] = None
    supplier_name: str
    supplier_abn: Optional[str] = None
    po_number: Optional[str] = None    # missing PO number = send to a person
    currency: str = "AUD"
    lines: list[InvoiceLine]
    subtotal: Decimal
    gst: Decimal
    total: Decimal

    @model_validator(mode="after")
    def check_maths(self):
        """Catch extraction mistakes: the numbers on the page must add up."""
        lines_sum = sum((l.line_total for l in self.lines), Decimal("0"))
        if abs(lines_sum - self.subtotal) > MONEY_TOLERANCE:
            raise ValueError(f"line totals {lines_sum} != subtotal {self.subtotal}")
        if abs(self.subtotal + self.gst - self.total) > MONEY_TOLERANCE:
            raise ValueError(f"subtotal + GST {self.subtotal + self.gst} != total {self.total}")
        return self


# ---------- Packing list (what physically arrived) ----------

class PackingLine(BaseModel):
    sku: Optional[str] = None
    description: str
    quantity_shipped: int = Field(ge=0)


class PackingList(BaseModel):
    packing_list_number: str
    ship_date: date
    supplier_name: str
    po_number: Optional[str] = None
    invoice_number: Optional[str] = None
    lines: list[PackingLine]
    total_cartons: Optional[int] = None
    gross_weight_kg: Optional[Decimal] = None
