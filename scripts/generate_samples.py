"""
Make fake (but realistic) supplier documents for testing the agent.

For each case it creates:
  - a purchase order        -> data/purchase_orders.json   (goes into the Django DB later)
  - a supplier invoice PDF  -> data/samples/INV-*.pdf
  - a packing list PDF      -> data/samples/PL-*.pdf
  - the correct answers     -> data/labels/<case_id>.json   (ground truth for accuracy tests)

Some cases contain deliberate problems, so the agent has something to catch:
  clean          everything matches the PO
  short_ship     packing list has fewer units than ordered
  price_change   invoice unit price differs from the PO
  missing_po     invoice has no PO number
  unknown_sku    invoice has an item that is not on the PO

Usage:
    python scripts/generate_samples.py --cases 40 --seed 7
"""
import argparse
import json
import random
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

# ---------- fake world (all invented) ----------

SUPPLIERS = [
    {"name": "Coastline Packaging Pty Ltd", "abn": "51 824 753 556", "city": "Dandenong South VIC"},
    {"name": "Southern Cross Hardware Supplies", "abn": "33 102 417 032", "city": "Laverton North VIC"},
    {"name": "BluePeak Electrical Wholesale", "abn": "86 605 210 774", "city": "Brisbane QLD"},
    {"name": "Harbour Freight Components", "abn": "12 004 044 937", "city": "Botany NSW"},
    {"name": "Redgum Industrial Parts", "abn": "74 172 177 893", "city": "Adelaide SA"},
]

PRODUCTS = [
    ("CTN-400", "Shipping carton 400x300x300", "2.85"),
    ("CTN-600", "Shipping carton 600x400x400", "4.10"),
    ("TPE-48C", "Packing tape 48mm clear (roll)", "1.95"),
    ("PLT-WRP", "Pallet stretch wrap 500mm", "18.50"),
    ("BLT-M10", "Hex bolt M10 x 50 (box of 50)", "14.20"),
    ("NUT-M10", "Hex nut M10 (box of 100)", "9.60"),
    ("CBL-25T", "TPS cable 2.5mm twin & earth (100m)", "139.00"),
    ("SWT-DBL", "Double power point, white", "12.75"),
    ("GLV-NIT", "Nitrile gloves L (box of 100)", "11.40"),
    ("LBL-4X6", "Thermal labels 4x6 (roll of 500)", "16.90"),
    ("FLT-ANT", "Anti-fatigue floor mat 900x600", "64.00"),
    ("HVL-VST", "Hi-vis vest, class D/N, L", "8.95"),
]

SCENARIOS = ["clean"] * 7 + ["short_ship", "price_change", "missing_po", "unknown_sku"]

# Three invoice layouts, so the agent can't rely on one fixed format.
INVOICE_STYLES = [
    {"title": "TAX INVOICE", "inv_label": "Invoice No.", "po_label": "PO Number", "date_label": "Invoice Date"},
    {"title": "Invoice", "inv_label": "Tax Invoice #", "po_label": "Your Ref", "date_label": "Date"},
    {"title": "TAX INVOICE / STATEMENT", "inv_label": "Document", "po_label": "Customer Order", "date_label": "Issued"},
]

BUYER = "Demo Warehouse Co. (fictional)\n12 Example Rd, Melbourne VIC 3000"
CENT = Decimal("0.01")


def money(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def fmt(x: Decimal) -> str:
    return f"${x:,.2f}"


# ---------- build one case ----------

def make_case(i: int, rng: random.Random) -> dict:
    supplier = rng.choice(SUPPLIERS)
    scenario = rng.choice(SCENARIOS)
    order_date = date(2026, 9, 1) + timedelta(days=rng.randint(0, 80))
    po_number = f"PO-{26000 + i}"

    picks = rng.sample(PRODUCTS, rng.randint(2, 5))
    po_lines = [
        {"sku": sku, "description": desc, "quantity_ordered": rng.choice([5, 10, 12, 20, 24, 50, 100]),
         "unit_price": price}
        for sku, desc, price in picks
    ]
    po = {"po_number": po_number, "order_date": order_date.isoformat(),
          "supplier_name": supplier["name"], "supplier_abn": supplier["abn"], "lines": po_lines}

    # Invoice starts as a copy of the PO, then we add the scenario's problem.
    inv_lines = [{"sku": l["sku"], "description": l["description"], "quantity": l["quantity_ordered"],
                  "unit_price": Decimal(l["unit_price"])} for l in po_lines]
    ship_qty = [l["quantity_ordered"] for l in po_lines]

    if scenario == "short_ship":
        k = rng.randrange(len(ship_qty))
        ship_qty[k] = max(0, ship_qty[k] - rng.randint(1, max(1, ship_qty[k] // 2)))
    elif scenario == "price_change":
        k = rng.randrange(len(inv_lines))
        inv_lines[k]["unit_price"] = money(inv_lines[k]["unit_price"] * Decimal(str(rng.choice([1.05, 1.08, 1.12]))))
    elif scenario == "unknown_sku":
        extra = rng.choice([p for p in PRODUCTS if p[0] not in {l["sku"] for l in po_lines}])
        inv_lines.append({"sku": extra[0], "description": extra[1], "quantity": rng.choice([2, 5, 10]),
                          "unit_price": Decimal(extra[2])})
        ship_qty.append(inv_lines[-1]["quantity"])

    for l in inv_lines:
        l["line_total"] = money(l["quantity"] * l["unit_price"])
    subtotal = money(sum((l["line_total"] for l in inv_lines), Decimal("0")))
    gst = money(subtotal * Decimal("0.10"))
    total = subtotal + gst

    inv_date = order_date + timedelta(days=rng.randint(3, 14))
    invoice = {
        "invoice_number": f"{rng.choice(['INV', 'SI', 'TI'])}-{rng.randint(100000, 999999)}",
        "invoice_date": inv_date.isoformat(),
        "due_date": (inv_date + timedelta(days=30)).isoformat(),
        "supplier_name": supplier["name"],
        "supplier_abn": supplier["abn"],
        "po_number": None if scenario == "missing_po" else po_number,
        "currency": "AUD",
        "lines": [{**l, "unit_price": str(l["unit_price"]), "line_total": str(l["line_total"])} for l in inv_lines],
        "subtotal": str(subtotal), "gst": str(gst), "total": str(total),
    }

    packing = {
        "packing_list_number": f"PL-{rng.randint(10000, 99999)}",
        "ship_date": (inv_date - timedelta(days=rng.randint(0, 2))).isoformat(),
        "supplier_name": supplier["name"],
        "po_number": po_number,
        "invoice_number": invoice["invoice_number"],
        "lines": [{"sku": l["sku"], "description": l["description"], "quantity_shipped": q}
                  for l, q in zip(inv_lines, ship_qty)],
        "total_cartons": rng.randint(1, 12),
        "gross_weight_kg": str(Decimal(rng.randint(40, 900)) / 10),
    }

    return {"case_id": f"case_{i:03d}", "scenario": scenario, "supplier": supplier,
            "invoice_style": rng.randrange(len(INVOICE_STYLES)),
            "purchase_order": po, "invoice": invoice, "packing_list": packing}


# ---------- draw PDFs ----------

STYLES = getSampleStyleSheet()


def table(rows, col_widths, header_bg=colors.HexColor("#e8e8e8")):
    t = Table(rows, colWidths=col_widths)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def draw_invoice(case: dict, path: Path):
    inv, sup = case["invoice"], case["supplier"]
    st = INVOICE_STYLES[case["invoice_style"]]
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm)
    s = []
    s.append(Paragraph(f"<b>{sup['name']}</b><br/>{sup['city']}<br/>ABN {sup['abn']}", STYLES["Normal"]))
    s.append(Spacer(1, 6 * mm))
    s.append(Paragraph(f"<b>{st['title']}</b>", STYLES["Title"]))

    meta = [[st["inv_label"], inv["invoice_number"]], [st["date_label"], inv["invoice_date"]],
            ["Due", inv["due_date"]]]
    if inv["po_number"]:
        meta.append([st["po_label"], inv["po_number"]])
    s.append(Table(meta, colWidths=[40 * mm, 60 * mm], style=[("FONTSIZE", (0, 0), (-1, -1), 9)]))
    s.append(Spacer(1, 4 * mm))
    s.append(Paragraph("<b>Bill to:</b><br/>" + BUYER.replace("\n", "<br/>"), STYLES["Normal"]))
    s.append(Spacer(1, 6 * mm))

    rows = [["Code", "Description", "Qty", "Unit $", "Amount $"]]
    for l in inv["lines"]:
        rows.append([l["sku"], Paragraph(l["description"], STYLES["Normal"]), str(l["quantity"]),
                     fmt(Decimal(l["unit_price"])), fmt(Decimal(l["line_total"]))])
    s.append(table(rows, [24 * mm, 76 * mm, 16 * mm, 26 * mm, 30 * mm]))
    s.append(Spacer(1, 4 * mm))

    totals = [["Subtotal (ex GST)", fmt(Decimal(inv["subtotal"]))], ["GST 10%", fmt(Decimal(inv["gst"]))],
              ["TOTAL AUD", fmt(Decimal(inv["total"]))]]
    s.append(Table(totals, colWidths=[40 * mm, 30 * mm], hAlign="RIGHT",
                   style=[("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold")]))
    s.append(Spacer(1, 8 * mm))
    s.append(Paragraph("Payment terms: 30 days. Fictional document generated for testing.", STYLES["Italic"]))
    doc.build(s)


def draw_packing_list(case: dict, path: Path):
    pl, sup = case["packing_list"], case["supplier"]
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm)
    s = [Paragraph(f"<b>{sup['name']}</b> &nbsp; ABN {sup['abn']}", STYLES["Normal"]),
         Spacer(1, 5 * mm), Paragraph("<b>PACKING SLIP</b>", STYLES["Title"])]
    meta = [["Packing list", pl["packing_list_number"]], ["Ship date", pl["ship_date"]],
            ["Order ref", pl["po_number"]], ["Invoice", pl["invoice_number"]],
            ["Cartons", str(pl["total_cartons"])], ["Gross weight", f"{pl['gross_weight_kg']} kg"]]
    s.append(Table(meta, colWidths=[35 * mm, 60 * mm], style=[("FONTSIZE", (0, 0), (-1, -1), 9)]))
    s.append(Spacer(1, 6 * mm))
    rows = [["Item", "Description", "Qty shipped"]]
    for l in pl["lines"]:
        rows.append([l["sku"], Paragraph(l["description"], STYLES["Normal"]), str(l["quantity_shipped"])])
    s.append(table(rows, [28 * mm, 110 * mm, 30 * mm]))
    s.append(Spacer(1, 8 * mm))
    s.append(Paragraph("Received by: ____________________  Date: __________", STYLES["Normal"]))
    doc.build(s)


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=40)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    (DATA / "samples").mkdir(parents=True, exist_ok=True)
    (DATA / "labels").mkdir(parents=True, exist_ok=True)

    pos, counts = [], {}
    for i in range(1, args.cases + 1):
        case = make_case(i, rng)
        draw_invoice(case, DATA / "samples" / f"{case['case_id']}_invoice.pdf")
        draw_packing_list(case, DATA / "samples" / f"{case['case_id']}_packing.pdf")
        label = {k: case[k] for k in ("case_id", "scenario", "invoice", "packing_list")}
        label["expected_po"] = case["purchase_order"]["po_number"]
        (DATA / "labels" / f"{case['case_id']}.json").write_text(json.dumps(label, indent=2))
        pos.append(case["purchase_order"])
        counts[case["scenario"]] = counts.get(case["scenario"], 0) + 1

    (DATA / "purchase_orders.json").write_text(json.dumps(pos, indent=2))
    print(f"Made {args.cases} cases -> {DATA}")
    for k, v in sorted(counts.items()):
        print(f"  {k:<13} {v}")


if __name__ == "__main__":
    main()
