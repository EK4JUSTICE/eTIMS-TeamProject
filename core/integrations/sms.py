import json
import os
from urllib.request import Request, urlopen


def send_sms(phone_number, message):
    username = os.getenv('AT_USERNAME')
    api_key = os.getenv('AT_API_KEY')
    base_url = os.getenv('AT_BASE_URL', 'https://api.sandbox.africastalking.com')
    if not username or not api_key:
        return {'mock': True}

    payload = {
        'username': username,
        'to': phone_number,
        'message': message,
    }
    request = Request(
        f'{base_url}/version1/messaging',
        data=json.dumps(payload).encode('utf-8'),
        headers={
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'apiKey': api_key,
        },
    )
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode('utf-8'))
