from django import forms
from django.forms import inlineformset_factory

from .models import (
    Branch,
    ExpenseVerification,
    Invoice,
    InvoiceLine,
    Item,
    StockInBatch,
    StockInLine,
    StockLedger,
)


class POSInvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = [
            'branch',
            'customer_name',
            'customer_pin',
        ]


class POSLineForm(forms.ModelForm):
    class Meta:
        model = InvoiceLine
        fields = [
            'item',
            'quantity',
            'unit_price',
            'tax_rate',
        ]


POSLineFormSet = inlineformset_factory(
    Invoice,
    InvoiceLine,
    form=POSLineForm,
    extra=3,
    can_delete=False,
)


class ItemForm(forms.ModelForm):
    class Meta:
        model = Item
        fields = ['name', 'barcode', 'class_code', 'unit', 'is_onboarded', 'reorder_level']


class StockAdjustForm(forms.ModelForm):
    class Meta:
        model = StockLedger
        fields = ['branch', 'item', 'quantity_on_hand']


class ExpenseVerificationForm(forms.ModelForm):
    class Meta:
        model = ExpenseVerification
        fields = [
            'supplier_name',
            'supplier_pin',
            'invoice_number',
            'amount',
            'issued_at',
            'document',
        ]


class StockInUploadForm(forms.ModelForm):
    class Meta:
        model = StockInBatch
        fields = [
            'branch',
            'supplier_name',
            'source_image',
        ]


class StockInLineForm(forms.ModelForm):
    class Meta:
        model = StockInLine
        fields = [
            'item_name',
            'quantity',
            'unit_cost',
            'item',
        ]


StockInLineFormSet = inlineformset_factory(
    StockInBatch,
    StockInLine,
    form=StockInLineForm,
    extra=3,
    can_delete=True,
)
