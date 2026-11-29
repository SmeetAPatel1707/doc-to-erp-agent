# Document-to-ERP Agent

An AI agent that reads supplier invoices and packing lists, checks them against purchase orders,
and enters them into an inventory system. Anything it is unsure about goes to a person for approval.

> 🚧 Work in progress. Week 2 of 8.

## The problem

In a warehouse, someone has to read every supplier invoice and packing slip, find the matching
purchase order, check quantities and prices, and type it all into the ERP. It is slow, boring and
easy to get wrong. A short shipment or a quiet price rise can go unnoticed.

## What this project does

1. **Reads** PDF invoices and packing lists (from a folder or an email inbox)
2. **Extracts** the key fields with an LLM into a strict schema
3. **Checks** the maths (line totals, GST, total)
4. **Matches** invoice ↔ purchase order ↔ packing list (3-way match)
5. **Decides**: auto-approve if everything matches, otherwise send to a person with the reason
6. **Writes** approved data into a Django inventory system through its REST API

## Results

_Coming in week 7: extraction accuracy, auto-approve rate, time per document, cost per document._

## Project layout

```
extraction/   schemas (Pydantic) and, later, the PDF + LLM extraction code
inventory/    Django inventory system (week 2)
agent/        LangGraph agent: extract → check → match → decide (week 5)
scripts/      helper scripts, e.g. the fake document generator
data/         generated sample PDFs, labels (ground truth) and purchase orders
docs/         design notes
tests/        pytest tests
```

## Run it

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python scripts/generate_samples.py --cases 40 --seed 7   # make test documents
pytest                                                   # check schemas and samples

python manage.py migrate                                 # create the database
python manage.py load_purchase_orders                    # load the 40 fake POs
python manage.py test inventory                          # API tests
python manage.py runserver                               # http://127.0.0.1:8000/api/
```

## Inventory API

| Method | URL | What it does |
|---|---|---|
| GET | `/api/purchase-orders/PO-26001/` | one PO with its lines |
| GET | `/api/purchase-orders/?supplier=<name>` | POs for a supplier |
| GET | `/api/products/CTN-400/` | product + stock on hand |
| POST | `/api/invoices/` | create an invoice (status `pending_review`) |
| GET | `/api/invoices/?status=pending_review` | the review queue |
| POST | `/api/invoices/<id>/approve/` | add stock, record movements, update PO status |
| POST | `/api/invoices/<id>/reject/` | reject with `{"reason": "..."}` |
| GET | `/api/stock-movements/` | stock history |

Built-in safety rules: no duplicate invoices per supplier, totals must add up,
unknown SKUs block approval, and approval runs in one database transaction.

## Test data

All documents are **fake**, made by `scripts/generate_samples.py`. Companies, ABNs and products are invented.
Each case has a deliberate scenario so the agent has something to catch:

| Scenario | What is wrong |
|---|---|
| `clean` | nothing, everything matches |
| `short_ship` | fewer units shipped than ordered |
| `price_change` | invoice price differs from the PO |
| `missing_po` | invoice has no PO number |
| `unknown_sku` | invoice has an item not on the PO |

Field definitions: [docs/fields.md](docs/fields.md)
