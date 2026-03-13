from django.urls import path

from . import api, views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('pos/', views.pos_sale, name='pos_sale'),
    path('connectivity/toggle/', views.toggle_connectivity, name='toggle_connectivity'),
    path('sync/', views.sync_transmissions, name='sync_transmissions'),
    path('inventory/', views.inventory, name='inventory'),
    path('inventory/items/new/', views.item_create, name='item_create'),
    path('inventory/stock/', views.stock_adjust, name='stock_adjust'),
    path('inventory/stock-in/', views.stock_in_upload, name='stock_in_upload'),
    path('inventory/stock-in/<int:batch_id>/', views.stock_in_review, name='stock_in_review'),
    path('inventory/stock-in/<int:batch_id>/confirm/', views.stock_in_confirm, name='stock_in_confirm'),
    path('expenses/', views.expense_verification, name='expense_verification'),
    path('branches/', views.branches, name='branches'),
    path('alerts/', views.alerts, name='alerts'),
    path('alerts/<int:alert_id>/resolve/', views.resolve_alert, name='resolve_alert'),
    path('invoices/<int:invoice_id>/', views.invoice_detail, name='invoice_detail'),
    path('invoices/<int:invoice_id>/pdf/', views.invoice_pdf, name='invoice_pdf'),
    path('tenant/switch/', views.tenant_switch, name='tenant_switch'),
    path('api/heartbeat/', api.heartbeat, name='api_heartbeat'),
    path('api/items/', api.items, name='api_items'),
    path('api/invoices/', api.invoices, name='api_invoices'),
    path('api/low-stock/', api.low_stock, name='api_low_stock'),
    path('react/', views.react_demo, name='react_demo'),
]
