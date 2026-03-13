from django.core.management.base import BaseCommand

from core.models import Branch, Item, Organization


class Command(BaseCommand):
    help = 'Seed demo organization, branches, and items.'

    def handle(self, *args, **options):
        org, _ = Organization.objects.get_or_create(
            pin='P000000000A',
            defaults={
                'name': 'Demo Traders',
                'vscu_code': 'VSCU-DEMO',
                'invoice_prefix': 'ET',
                'plan': 'FREE',
                'monthly_invoice_limit': 20,
                'preferred_supplier_name': 'Vision ERP Wholesalers',
                'preferred_supplier_url': 'https://www.visionerpsolutions.com',
                'preferred_supplier_discount': '(5% off)',
                'alert_phone': '254700000000',
            },
        )
        Branch.objects.get_or_create(organization=org, code='HQ', defaults={'name': 'Head Office'})
        Branch.objects.get_or_create(organization=org, code='CBD', defaults={'name': 'CBD Branch'})

        items = [
            ('Maize Flour 2kg', 'BC-1001', 'FOOD', 'PKT'),
            ('Cooking Oil 1L', 'BC-1002', 'FOOD', 'BTL'),
            ('Sugar 1kg', 'BC-1003', 'FOOD', 'PKT'),
            ('Bar Soap 175g', 'BC-2001', 'HOME', 'EA'),
            ('Toothpaste 100ml', 'BC-2002', 'HOME', 'EA'),
            ('Soft Drink 500ml', 'BC-3001', 'BEV', 'BTL'),
            ('Bread Loaf', 'BC-4001', 'BAKERY', 'EA'),
            ('Milk 500ml', 'BC-5001', 'DAIRY', 'PKT'),
        ]
        for name, barcode, class_code, unit in items:
            Item.objects.update_or_create(
                organization=org,
                name=name,
                defaults={
                    'barcode': barcode,
                    'class_code': class_code,
                    'unit': unit,
                    'is_onboarded': True,
                },
            )
        self.stdout.write(self.style.SUCCESS('Demo data ready.'))
