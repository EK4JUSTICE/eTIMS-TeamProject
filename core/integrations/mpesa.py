import base64
import json
import os
from datetime import datetime
from urllib.request import Request, urlopen


def _get_env(name, default=''):
    return os.getenv(name, default)


def build_password(shortcode, passkey, timestamp):
    raw = f"{shortcode}{passkey}{timestamp}"
    return base64.b64encode(raw.encode('utf-8')).decode('utf-8')


def stk_push(phone_number, amount, account_reference, transaction_desc):
    consumer_key = _get_env('MPESA_CONSUMER_KEY')
    consumer_secret = _get_env('MPESA_CONSUMER_SECRET')
    shortcode = _get_env('MPESA_SHORTCODE')
    passkey = _get_env('MPESA_PASSKEY')
    callback_url = _get_env('MPESA_CALLBACK_URL', 'https://example.com/mpesa/callback')

    if not all([consumer_key, consumer_secret, shortcode, passkey]):
        return {
            'mock': True,
            'ResponseCode': '0',
            'CheckoutRequestID': 'MOCK-CHECKOUT',
            'MerchantRequestID': 'MOCK-MERCHANT',
        }

    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    password = build_password(shortcode, passkey, timestamp)

    payload = {
        'BusinessShortCode': shortcode,
        'Password': password,
        'Timestamp': timestamp,
        'TransactionType': 'CustomerPayBillOnline',
        'Amount': int(amount),
        'PartyA': phone_number,
        'PartyB': shortcode,
        'PhoneNumber': phone_number,
        'CallBackURL': callback_url,
        'AccountReference': account_reference,
        'TransactionDesc': transaction_desc,
    }

    # Token is expected to be supplied by your auth flow; for demo we use env.
    access_token = _get_env('MPESA_ACCESS_TOKEN')
    if not access_token:
        return {
            'mock': True,
            'ResponseCode': '0',
            'CheckoutRequestID': 'MOCK-CHECKOUT',
            'MerchantRequestID': 'MOCK-MERCHANT',
        }

    request = Request(
        _get_env('MPESA_STK_URL', 'https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest'),
        data=json.dumps(payload).encode('utf-8'),
        headers={
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {access_token}',
        },
    )
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode('utf-8'))
