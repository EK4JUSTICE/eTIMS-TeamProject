from decimal import Decimal
from random import choice, randint

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import Branch, Invoice, InvoiceLine, Item, Organization, StockLedger
from core.services import build_qr_payload, calculate_invoice_totals, queue_transmission


class Command(BaseCommand):
    help = "Seed demo invoices, lines, and stock ledgers."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=8, help="Number of invoices to create.")

    def handle(self, *args, **options):
        count = options["count"]
        org = Organization.objects.first()
        if not org:
            self.stdout.write(self.style.WARNING("No organization found. Run seed_demo first."))
            return

        branch = org.branches.first() or Branch.objects.create(organization=org, code="HQ", name="Head Office")
        items = list(org.items.all())
        if not items:
            items = [
                Item.objects.create(
                    organization=org,
                    name="Sample Item",
                    class_code="GEN",
                    unit="EA",
                    is_onboarded=True,
                )
            ]

        # Ensure stock ledgers exist with healthy quantities.
        for item in items:
            ledger, _ = StockLedger.objects.get_or_create(
                organization=org,
                branch=branch,
                item=item,
                defaults={"quantity_on_hand": Decimal("150.00")},
            )
            if ledger.quantity_on_hand < 50:
                ledger.quantity_on_hand = Decimal("150.00")
                ledger.save(update_fields=["quantity_on_hand", "updated_at"])

        created = 0
        for _ in range(count):
            invoice = Invoice.objects.create(
                organization=org,
                branch=branch,
                number=org.next_invoice_number(),
                serial=f"{org.vscu_code}-{timezone.now().strftime('%H%M%S')}",
                invoice_type="SALE",
                customer_name=choice(
                    [
                        "Walk-in",
                        "Kilele Traders",
                        "Sawa Wholesalers",
                        "Unga Mart",
                    ]
                ),
                issued_at=timezone.now(),
                status="ISSUED",
                payment_status=choice(["UNPAID", "PENDING", "PAID"]),
            )

            lines = randint(1, 4)
            for _ in range(lines):
                item = choice(items)
                quantity = Decimal(str(randint(1, 5)))
                unit_price = Decimal(str(randint(80, 450)))
                InvoiceLine.objects.create(
                    invoice=invoice,
                    item=item,
                    quantity=quantity,
                    unit_price=unit_price,
                    tax_rate=Decimal("16.00"),
                )

            calculate_invoice_totals(invoice)
            payload, checksum = build_qr_payload(invoice)
            invoice.qr_payload = payload
            invoice.checksum = checksum
            invoice.save(update_fields=["qr_payload", "checksum"])
            queue_transmission(invoice)
            created += 1

        self.stdout.write(self.style.SUCCESS(f"Created {created} demo invoices."))
