import json
import os
from urllib.request import Request, urlopen


def send_whatsapp(phone_number, message):
    webhook = os.getenv('WHATSAPP_WEBHOOK_URL')
    if not webhook:
        return {'mock': True}

    payload = {'to': phone_number, 'message': message}
    request = Request(
        webhook,
        data=json.dumps(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
    )
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode('utf-8'))
