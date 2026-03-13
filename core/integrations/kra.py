import json
import os
from urllib.request import Request, urlopen


def _env(name, default=''):
    return os.getenv(name, default)


def transmit_invoice(payload):
    base_url = _env('KRA_BASE_URL', 'https://etims-sbx.kra.go.ke')
    endpoint = _env('KRA_INVOICE_ENDPOINT', '/api/v1/invoices')
    api_key = _env('KRA_API_KEY')
    if not api_key:
        return {'mock': True, 'status': 'ACCEPTED', 'qrPayload': payload.get('qrPayload', '')}

    request = Request(
        f"{base_url.rstrip('/')}{endpoint}",
        data=json.dumps(payload).encode('utf-8'),
        headers={
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {api_key}',
        },
    )
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode('utf-8'))
