"""
Load data/purchase_orders.json into the database.

    python manage.py load_purchase_orders

Safe to run more than once: existing records are reused, not duplicated.
"""
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from inventory.models import POLine, Product, PurchaseOrder, Supplier


class Command(BaseCommand):
    help = "Load fake purchase orders made by scripts/generate_samples.py"

    def add_arguments(self, parser):
        parser.add_argument("--file", default=str(Path(settings.BASE_DIR) / "data" / "purchase_orders.json"))

    @transaction.atomic
    def handle(self, *args, **opts):
        path = Path(opts["file"])
        if not path.exists():
            raise CommandError(f"{path} not found. Run: python scripts/generate_samples.py")

        created = 0
        for po_data in json.loads(path.read_text()):
            supplier, _ = Supplier.objects.get_or_create(
                name=po_data["supplier_name"], defaults={"abn": po_data.get("supplier_abn")}
            )
            po, is_new = PurchaseOrder.objects.get_or_create(
                po_number=po_data["po_number"],
                defaults={"supplier": supplier, "order_date": po_data["order_date"]},
            )
            if not is_new:
                continue
            created += 1
            for line in po_data["lines"]:
                product, _ = Product.objects.get_or_create(
                    sku=line["sku"],
                    defaults={"description": line["description"], "unit_price": line["unit_price"]},
                )
                POLine.objects.create(
                    purchase_order=po, product=product,
                    quantity_ordered=line["quantity_ordered"], unit_price=line["unit_price"],
                )

        self.stdout.write(self.style.SUCCESS(
            f"Loaded {created} new purchase orders. "
            f"Totals: {Supplier.objects.count()} suppliers, {Product.objects.count()} products, "
            f"{PurchaseOrder.objects.count()} POs."
        ))
