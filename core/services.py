import hashlib
import json
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .integrations.kra import transmit_invoice as kra_transmit
from .integrations.sms import send_sms
from .integrations.whatsapp import send_whatsapp
from .models import InventoryAlert, KRARegistryEntry, StockLedger, Transmission


def build_qr_payload(invoice):
    base = f"{invoice.number}|{invoice.organization.pin}|{invoice.total}|{invoice.issued_at.isoformat()}"
    checksum = hashlib.sha256(base.encode('utf-8')).hexdigest()
    return base, checksum


def calculate_invoice_totals(invoice):
    total = Decimal('0')
    for line in invoice.lines.all():
        line_total = (line.quantity * line.unit_price) * (Decimal('1') + (line.tax_rate / Decimal('100')))
        line.line_total = line_total
        line.save(update_fields=['line_total'])
        total += line_total
    invoice.total = total
    invoice.save(update_fields=['total'])


def reconcile_stock(invoice):
    for line in invoice.lines.select_related('item'):
        ledger, _ = StockLedger.objects.get_or_create(
            organization=invoice.organization,
            branch=invoice.branch,
            item=line.item,
            defaults={'quantity_on_hand': 0},
        )
        if not line.item.is_onboarded:
            InventoryAlert.objects.create(
                organization=invoice.organization,
                branch=invoice.branch,
                item=line.item,
                message='Item not onboarded in eTIMS.',
            )
        if ledger.quantity_on_hand < line.quantity:
            InventoryAlert.objects.create(
                organization=invoice.organization,
                branch=invoice.branch,
                item=line.item,
                message='Insufficient stock vs ledger quantity.',
            )
        ledger.quantity_on_hand = ledger.quantity_on_hand - line.quantity
        ledger.save(update_fields=['quantity_on_hand', 'updated_at'])

        if ledger.quantity_on_hand < 10:
            InventoryAlert.objects.get_or_create(
                organization=invoice.organization,
                branch=invoice.branch,
                item=line.item,
                message='Low stock alert (below 10 units).',
            )
            if invoice.organization.alert_phone:
                message = f"Low stock: {line.item.name} at {invoice.branch.code} ({ledger.quantity_on_hand})."
                send_sms(invoice.organization.alert_phone, message)
                send_whatsapp(invoice.organization.alert_phone, message)


def queue_transmission(invoice):
    Transmission.objects.get_or_create(
        organization=invoice.organization,
        invoice=invoice,
        defaults={'status': 'PENDING'},
    )


def transmit_invoice(invoice):
    transmission = getattr(invoice, 'transmission', None)
    if transmission is None:
        transmission = Transmission.objects.create(
            organization=invoice.organization,
            invoice=invoice,
            status='PENDING',
        )

    transmission.attempts += 1
    transmission.last_attempt_at = timezone.now()

    payload = {
        'invoiceNumber': invoice.number,
        'supplierPin': invoice.organization.pin,
        'buyerPin': invoice.customer_pin or '',
        'amount': str(invoice.total),
        'issuedAt': invoice.issued_at.isoformat(),
        'qrPayload': invoice.qr_payload,
    }

    try:
        response = kra_transmit(payload)
        if response.get('status', '').upper() in {'ACCEPTED', 'SUCCESS'} or response.get('mock'):
            KRARegistryEntry.objects.get_or_create(
                invoice_number=invoice.number,
                defaults={
                    'supplier_pin': invoice.organization.pin,
                    'buyer_pin': invoice.customer_pin or '',
                    'amount': invoice.total,
                    'issued_at': invoice.issued_at,
                },
            )
            transmission.status = 'SENT'
            transmission.last_error = ''
        else:
            transmission.status = 'FAILED'
            transmission.last_error = json.dumps(response)[:500]
        transmission.save(update_fields=['status', 'attempts', 'last_attempt_at', 'last_error'])
    except Exception as exc:  # noqa: BLE001
        transmission.status = 'FAILED'
        transmission.last_error = str(exc)
        transmission.save(update_fields=['status', 'attempts', 'last_attempt_at', 'last_error'])


def sync_pending_invoices(organization):
    with transaction.atomic():
        pending = Transmission.objects.select_related('invoice').filter(
            organization=organization,
            status='PENDING',
        )
        for transmission in pending:
            transmit_invoice(transmission.invoice)
