# Fields to extract

The code version of this list is `extraction/schemas.py`. Keep both in sync.

## Supplier invoice

| Field | Required | Example | Why it matters |
|---|---|---|---|
| invoice_number | yes | INV-482913 | stop the same invoice being entered twice |
| invoice_date | yes | 2026-10-14 | |
| due_date | no | 2026-11-13 | payment planning |
| supplier_name | yes | Coastline Packaging Pty Ltd | match to supplier record |
| supplier_abn | no | 51 824 753 556 | stronger supplier match than the name |
| po_number | no* | PO-26012 | key for matching. *Missing = send to a person |
| currency | yes | AUD | |
| lines[].sku | no | CTN-400 | match to product |
| lines[].description | yes | Shipping carton 400x300x300 | fallback when SKU is missing |
| lines[].quantity | yes | 50 | compare with PO and packing list |
| lines[].unit_price | yes | 2.85 | compare with PO price |
| lines[].line_total | yes | 142.50 | maths check |
| subtotal | yes | 1,204.30 | maths check |
| gst | yes | 120.43 | must be 10% of subtotal |
| total | yes | 1,324.73 | maths check |

## Packing list

| Field | Required | Example |
|---|---|---|
| packing_list_number | yes | PL-55120 |
| ship_date | yes | 2026-10-13 |
| supplier_name | yes | |
| po_number | no | PO-26012 |
| invoice_number | no | INV-482913 |
| lines[].sku | no | CTN-400 |
| lines[].description | yes | |
| lines[].quantity_shipped | yes | 48 |
| total_cartons | no | 6 |
| gross_weight_kg | no | 52.4 |

## Matching rules (draft, for week 5)

- **Auto-approve** only if: PO found, every SKU on the PO, quantities equal on all three documents,
  unit price within 2% of the PO, maths checks pass, and every field's confidence is above the threshold.
- **Send to a person** otherwise, with the exact reason (e.g. "CTN-400: ordered 50, shipped 48").
