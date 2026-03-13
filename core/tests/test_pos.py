from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from core.models import Branch, Invoice, Item, Organization


class PosSaleTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(
            name="Demo Traders",
            pin="P000000000A",
            vscu_code="VSCU-DEMO",
            invoice_prefix="ET",
            plan="FREE",
            monthly_invoice_limit=20,
        )
        self.branch = Branch.objects.create(organization=self.org, code="HQ", name="Head Office")
        self.item = Item.objects.create(
            organization=self.org,
            name="Maize Flour 2kg",
            class_code="FOOD",
            unit="PKT",
            is_onboarded=True,
        )

    def test_pos_sale_creates_invoice_and_line(self):
        url = reverse("pos_sale")
        payload = {
            "branch": str(self.branch.id),
            "customer_name": "Walk-in",
            "customer_pin": "",
            "invoiceline_set-TOTAL_FORMS": "1",
            "invoiceline_set-INITIAL_FORMS": "0",
            "invoiceline_set-MIN_NUM_FORMS": "0",
            "invoiceline_set-MAX_NUM_FORMS": "1000",
            "invoiceline_set-0-item": str(self.item.id),
            "invoiceline_set-0-quantity": "2",
            "invoiceline_set-0-unit_price": "100",
            "invoiceline_set-0-tax_rate": "16",
        }

        response = self.client.post(url, payload, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Invoice.objects.count(), 1)
        invoice = Invoice.objects.select_related("branch").get()
        self.assertEqual(invoice.branch_id, self.branch.id)
        self.assertEqual(invoice.lines.count(), 1)
        self.assertEqual(invoice.payment_status, "UNPAID")
        self.assertEqual(invoice.total, Decimal("232.00"))
