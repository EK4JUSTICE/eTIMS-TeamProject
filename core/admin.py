from django.contrib import admin

from .models import (
    Branch,
    ExpenseVerification,
    InventoryAlert,
    Invoice,
    InvoiceLine,
    Item,
    KRARegistryEntry,
    MpesaTransaction,
    Organization,
    StockInBatch,
    StockInLine,
    StockLedger,
    Transmission,
)


class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('number', 'organization', 'branch', 'total', 'status', 'is_offline')
    inlines = [InvoiceLineInline]


admin.site.register(Organization)
admin.site.register(Branch)
admin.site.register(Item)
admin.site.register(StockLedger)
admin.site.register(Transmission)
admin.site.register(KRARegistryEntry)
admin.site.register(InventoryAlert)
admin.site.register(ExpenseVerification)
admin.site.register(StockInBatch)
admin.site.register(StockInLine)
admin.site.register(MpesaTransaction)
