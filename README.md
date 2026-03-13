# eTIMS Proxy (Qualification Build)

This project is a Django-based eTIMS Proxy that demonstrates:
- Offline-first invoicing with auto-sync
- KRA sandbox integration scaffold
- OCR stock-in
- M-Pesa STK push (sandbox/mock)
- Low stock alerts (SMS)
- Freemium vs Hustler limits
- React-based heartbeat dashboard

## Quick start
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

## Optional integrations (environment variables)
```bash
# Use PostgreSQL via docker-compose if needed
docker compose up -d
pip install -r requirements-postgres.txt
pip install -r requirements-ocr.txt

# PostgreSQL
DATABASE_URL=postgres://user:pass@localhost:5432/etims

# KRA sandbox
KRA_BASE_URL=https://etims-sbx.kra.go.ke
KRA_INVOICE_ENDPOINT=/api/v1/invoices
KRA_API_KEY=your_api_key

# M-Pesa (Daraja)
MPESA_CONSUMER_KEY=
MPESA_CONSUMER_SECRET=
MPESA_SHORTCODE=
MPESA_PASSKEY=
MPESA_ACCESS_TOKEN=
MPESA_STK_URL=https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest
MPESA_CALLBACK_URL=https://example.com/mpesa/callback

# Africa's Talking (SMS)
AT_USERNAME=
AT_API_KEY=
AT_BASE_URL=https://api.sandbox.africastalking.com

# WhatsApp (generic webhook integration)
WHATSAPP_WEBHOOK_URL=
```

## React demo
Open `/react/` for the React console (served via CDN React).
