from django.core.management.base import BaseCommand

from core.models import Organization
from core.services import sync_pending_invoices


class Command(BaseCommand):
    help = 'Sync pending eTIMS transmissions for all organizations.'

    def handle(self, *args, **options):
        for org in Organization.objects.all():
            if org.is_online:
                sync_pending_invoices(org)
                self.stdout.write(self.style.SUCCESS(f'Synced {org.name}'))
            else:
                self.stdout.write(self.style.WARNING(f'Skipped {org.name} (offline)'))
