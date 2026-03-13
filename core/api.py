from django.http import JsonResponse
from django.utils import timezone

from .views import get_active_org


def heartbeat(request):
    org = get_active_org(request)
    data = {
        'organization': org.name,
        'plan': org.plan,
        'pending': org.transmissions.filter(status='PENDING').count(),
        'sent': org.transmissions.filter(status='SENT').count(),
        'failed': org.transmissions.filter(status='FAILED').count(),
        'month_invoices': org.invoices.filter(
            issued_at__gte=timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0),
        ).count(),
        'limit': org.monthly_invoice_limit,
    }
    return JsonResponse(data)


def items(request):
    org = get_active_org(request)
    data = [
        {
            'id': item.id,
            'name': item.name,
            'barcode': item.barcode,
            'class_code': item.class_code,
            'unit': item.unit,
        }
        for item in org.items.order_by('name')
    ]
    return JsonResponse({'items': data})


def invoices(request):
    org = get_active_org(request)
    data = [
        {
            'number': invoice.number,
            'total': str(invoice.total),
            'status': invoice.status,
            'payment_status': invoice.payment_status,
            'issued_at': invoice.issued_at.isoformat(),
        }
        for invoice in org.invoices.order_by('-issued_at')[:20]
    ]
    return JsonResponse({'invoices': data})


def low_stock(request):
    org = get_active_org(request)
    low = org.stock_ledgers.select_related('item', 'branch').filter(quantity_on_hand__lt=10)
    data = [
        {
            'item': ledger.item.name,
            'branch': ledger.branch.code,
            'quantity': str(ledger.quantity_on_hand),
        }
        for ledger in low
    ]
    return JsonResponse({'low_stock': data})
