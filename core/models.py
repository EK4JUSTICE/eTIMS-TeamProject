from django.conf import settings
from django.db import models, transaction
from django.db.models import F
from django.utils import timezone


class Organization(models.Model):
    PLAN_CHOICES = [
        ('FREE', 'Freemium'),
        ('HUSTLER', 'Hustler'),
    ]

    name = models.CharField(max_length=200)
    pin = models.CharField(max_length=20, unique=True)
    vscu_code = models.CharField(max_length=50, blank=True)
    invoice_prefix = models.CharField(max_length=10, default='ET')
    next_invoice_seq = models.PositiveIntegerField(default=1)
    is_online = models.BooleanField(default=True)
    plan = models.CharField(max_length=20, choices=PLAN_CHOICES, default='FREE')
    monthly_invoice_limit = models.PositiveIntegerField(default=20)
    preferred_supplier_name = models.CharField(max_length=120, blank=True)
    preferred_supplier_url = models.CharField(max_length=200, blank=True)
    preferred_supplier_discount = models.CharField(max_length=40, blank=True)
    alert_phone = models.CharField(max_length=20, blank=True)

    def __str__(self):
        return f"{self.name} ({self.pin})"

    def next_invoice_number(self):
        with transaction.atomic():
            Organization.objects.filter(pk=self.pk).update(next_invoice_seq=F('next_invoice_seq') + 1)
            self.refresh_from_db(fields=['next_invoice_seq'])
            seq = self.next_invoice_seq - 1
        date_part = timezone.now().strftime('%Y%m%d')
        return f"{self.invoice_prefix}-{date_part}-{seq:06d}"


class Branch(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='branches')
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20)
    location = models.CharField(max_length=200, blank=True)

    class Meta:
        unique_together = ('organization', 'code')

    def __str__(self):
        return f"{self.name} ({self.code})"


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='profiles')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True)
    role = models.CharField(max_length=50, default='owner')

    def __str__(self):
        return f"{self.user.username} - {self.organization.pin}"


class Item(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='items')
    name = models.CharField(max_length=200)
    barcode = models.CharField(max_length=50, blank=True)
    class_code = models.CharField(max_length=50)
    unit = models.CharField(max_length=30, default='EA')
    is_onboarded = models.BooleanField(default=True)
    reorder_level = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('organization', 'name')

    def __str__(self):
        return self.name


class StockLedger(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='stock_ledgers')
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='stock_ledgers')
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='stock_ledgers')
    quantity_on_hand = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('organization', 'branch', 'item')

    def __str__(self):
        return f"{self.item.name} @ {self.branch.code}"


class Invoice(models.Model):
    STATUS_CHOICES = [
        ('ISSUED', 'Issued'),
        ('CANCELLED', 'Cancelled'),
    ]
    TYPE_CHOICES = [
        ('SALE', 'Sale'),
        ('CREDIT', 'Credit Note'),
    ]
    PAYMENT_CHOICES = [
        ('UNPAID', 'Unpaid'),
        ('PENDING', 'Pending'),
        ('PAID', 'Paid'),
        ('FAILED', 'Failed'),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='invoices')
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='invoices')
    number = models.CharField(max_length=50)
    serial = models.CharField(max_length=50)
    invoice_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='SALE')
    original_invoice = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True)
    customer_name = models.CharField(max_length=200, blank=True)
    customer_pin = models.CharField(max_length=20, blank=True)
    issued_at = models.DateTimeField(default=timezone.now)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ISSUED')
    is_offline = models.BooleanField(default=False)
    qr_payload = models.TextField(blank=True)
    checksum = models.CharField(max_length=64, blank=True)
    payment_status = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default='UNPAID')
    payment_reference = models.CharField(max_length=120, blank=True)

    class Meta:
        unique_together = ('organization', 'number')

    def __str__(self):
        return self.number


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='lines')
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=16)
    line_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)


class Transmission(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('SENT', 'Sent'),
        ('FAILED', 'Failed'),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='transmissions')
    invoice = models.OneToOneField(Invoice, on_delete=models.CASCADE, related_name='transmission')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.invoice.number} - {self.status}"


class KRARegistryEntry(models.Model):
    invoice_number = models.CharField(max_length=50, unique=True)
    supplier_pin = models.CharField(max_length=20)
    buyer_pin = models.CharField(max_length=20, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    issued_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.invoice_number


class InventoryAlert(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='inventory_alerts')
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='inventory_alerts')
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='inventory_alerts')
    message = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved = models.BooleanField(default=False)


class ExpenseVerification(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='expense_checks')
    supplier_name = models.CharField(max_length=200)
    supplier_pin = models.CharField(max_length=20, blank=True)
    invoice_number = models.CharField(max_length=50)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    issued_at = models.DateField()
    document = models.FileField(upload_to='expense_docs/', blank=True, null=True)
    is_verified = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_notes = models.TextField(blank=True)

    def __str__(self):
        return self.invoice_number


class StockInBatch(models.Model):
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('CONFIRMED', 'Confirmed'),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='stock_batches')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True)
    supplier_name = models.CharField(max_length=200, blank=True)
    source_image = models.FileField(upload_to='stock_in/', blank=True, null=True)
    raw_ocr_text = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='DRAFT')
    created_at = models.DateTimeField(auto_now_add=True)


class StockInLine(models.Model):
    batch = models.ForeignKey(StockInBatch, on_delete=models.CASCADE, related_name='lines')
    item_name = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    item = models.ForeignKey(Item, on_delete=models.SET_NULL, null=True, blank=True)


class MpesaTransaction(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('SUCCESS', 'Success'),
        ('FAILED', 'Failed'),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='mpesa_transactions')
    invoice = models.ForeignKey(Invoice, on_delete=models.SET_NULL, null=True, blank=True)
    phone_number = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    checkout_request_id = models.CharField(max_length=120, blank=True)
    merchant_request_id = models.CharField(max_length=120, blank=True)
    receipt_number = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
