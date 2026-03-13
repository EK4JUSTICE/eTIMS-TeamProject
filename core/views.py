from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import (
    ExpenseVerificationForm,
    ItemForm,
    POSInvoiceForm,
    POSLineFormSet,
    StockInLineFormSet,
    StockInUploadForm,
    StockAdjustForm,
)
from .integrations.mpesa import stk_push
from .integrations.ocr import extract_text, parse_lines
from .models import (
    Branch,
    ExpenseVerification,
    InventoryAlert,
    Item,
    KRARegistryEntry,
    MpesaTransaction,
    Organization,
    StockInBatch,
)
from .services import (
    build_qr_payload,
    calculate_invoice_totals,
    queue_transmission,
    reconcile_stock,
    sync_pending_invoices,
    transmit_invoice,
)


def get_active_org(request=None):
    org = None
    if request is not None:
        active_org_id = request.session.get('active_org_id')
        if active_org_id:
            org = Organization.objects.filter(id=active_org_id).first()
    if org is None:
        org = Organization.objects.first()
    if org:
        return org
    org = Organization.objects.create(
        name='Demo Traders',
        pin='P000000000A',
        vscu_code='VSCU-DEMO',
        invoice_prefix='ET',
        preferred_supplier_name='Vision ERP Wholesalers',
        preferred_supplier_url='https://www.visionerpsolutions.com',
        preferred_supplier_discount='(5% off)',
    )
    Branch.objects.get_or_create(organization=org, code='HQ', defaults={'name': 'Head Office'})
    return org


def dashboard(request):
    org = get_active_org(request)
    pending = org.transmissions.filter(status='PENDING').count()
    sent = org.transmissions.filter(status='SENT').count()
    failed = org.transmissions.filter(status='FAILED').count()
    alerts = org.inventory_alerts.filter(resolved=False).order_by('-created_at')[:5]
    invoices = org.invoices.order_by('-issued_at')[:8]
    return render(
        request,
        'core/dashboard.html',
        {
            'org': org,
            'pending': pending,
            'sent': sent,
            'failed': failed,
            'alerts': alerts,
            'invoices': invoices,
        },
    )


def pos_sale(request):
    org = get_active_org(request)
    items = org.items.order_by('name')
    if request.method == 'POST':
        form = POSInvoiceForm(request.POST)
        formset = POSLineFormSet(request.POST)
        form.fields['branch'].queryset = org.branches.all()
        for line_form in formset:
            line_form.fields['item'].queryset = org.items.all()
        if form.is_valid() and formset.is_valid():
            valid_lines = [
                line
                for line in formset
                if line.cleaned_data
                and line.cleaned_data.get('item')
                and line.cleaned_data.get('quantity')
            ]
            if not valid_lines:
                messages.warning(request, 'Add at least one line item.')
                return redirect('pos_sale')
            if org.plan == 'FREE':
                month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                issued_count = org.invoices.filter(issued_at__gte=month_start).count()
                if org.monthly_invoice_limit and issued_count >= org.monthly_invoice_limit:
                    messages.warning(request, 'Monthly invoice limit reached. Upgrade to Hustler.')
                    return redirect('pos_sale')
            with transaction.atomic():
                invoice = form.save(commit=False)
                invoice.organization = org
                invoice.number = org.next_invoice_number()
                invoice.serial = f"{org.vscu_code}-{timezone.now().strftime('%H%M%S')}"
                invoice.is_offline = not org.is_online
                invoice.save()
                formset.instance = invoice
                formset.save()
                calculate_invoice_totals(invoice)
                payload, checksum = build_qr_payload(invoice)
                invoice.qr_payload = payload
                invoice.checksum = checksum
                invoice.save(update_fields=['qr_payload', 'checksum'])
                reconcile_stock(invoice)
                use_mpesa = request.POST.get('use_mpesa') == 'on'
                mpesa_phone = request.POST.get('mpesa_phone', '').strip()
                if use_mpesa and mpesa_phone:
                    response = stk_push(mpesa_phone, invoice.total, invoice.number, 'eTIMS Sale')
                    mpesa_txn = MpesaTransaction.objects.create(
                        organization=org,
                        invoice=invoice,
                        phone_number=mpesa_phone,
                        amount=invoice.total,
                        status='SUCCESS' if response.get('ResponseCode') == '0' else 'FAILED',
                        checkout_request_id=response.get('CheckoutRequestID', ''),
                        merchant_request_id=response.get('MerchantRequestID', ''),
                    )
                    if mpesa_txn.status == 'SUCCESS':
                        invoice.payment_status = 'PAID'
                        invoice.payment_reference = mpesa_txn.checkout_request_id
                    else:
                        invoice.payment_status = 'FAILED'
                    invoice.save(update_fields=['payment_status', 'payment_reference'])
                if org.is_online:
                    transmit_invoice(invoice)
                else:
                    queue_transmission(invoice)
            messages.success(request, 'Invoice issued and queued for eTIMS transmission.')
            return redirect('pos_sale')
    else:
        form = POSInvoiceForm()
        formset = POSLineFormSet()
        form.fields['branch'].queryset = org.branches.all()
        for line_form in formset:
            line_form.fields['item'].queryset = org.items.all()
    return render(
        request,
        'core/pos_sale.html',
        {
            'org': org,
            'form': form,
            'formset': formset,
            'items': items,
        },
    )


def toggle_connectivity(request):
    org = get_active_org(request)
    org.is_online = not org.is_online
    org.save(update_fields=['is_online'])
    status = 'online' if org.is_online else 'offline'
    messages.info(request, f'Connectivity set to {status}.')
    return redirect('dashboard')


def sync_transmissions(request):
    org = get_active_org(request)
    if not org.is_online:
        messages.warning(request, 'Cannot sync while offline.')
        return redirect('dashboard')
    sync_pending_invoices(org)
    messages.success(request, 'Pending invoices synced to KRA registry.')
    return redirect('dashboard')


def inventory(request):
    org = get_active_org(request)
    items = org.items.order_by('name')
    ledgers = org.stock_ledgers.select_related('item', 'branch').order_by('item__name')
    return render(
        request,
        'core/inventory.html',
        {
            'org': org,
            'items': items,
            'ledgers': ledgers,
        },
    )


def item_create(request):
    org = get_active_org(request)
    if request.method == 'POST':
        form = ItemForm(request.POST)
        if form.is_valid():
            item = form.save(commit=False)
            item.organization = org
            item.save()
            messages.success(request, 'Item onboarded.')
            return redirect('inventory')
    else:
        form = ItemForm()
    return render(request, 'core/item_form.html', {'form': form, 'org': org})


def stock_adjust(request):
    org = get_active_org(request)
    if request.method == 'POST':
        form = StockAdjustForm(request.POST)
        form.fields['branch'].queryset = org.branches.all()
        form.fields['item'].queryset = org.items.all()
        if form.is_valid():
            ledger = form.save(commit=False)
            ledger.organization = org
            ledger.save()
            messages.success(request, 'Stock ledger updated.')
            return redirect('inventory')
    else:
        form = StockAdjustForm()
        form.fields['branch'].queryset = org.branches.all()
        form.fields['item'].queryset = org.items.all()
    return render(request, 'core/stock_adjust.html', {'form': form, 'org': org})


def expense_verification(request):
    org = get_active_org(request)
    if request.method == 'POST':
        form = ExpenseVerificationForm(request.POST, request.FILES)
        if form.is_valid():
            record = form.save(commit=False)
            record.organization = org
            entry = KRARegistryEntry.objects.filter(invoice_number=record.invoice_number).first()
            if entry and entry.amount == record.amount:
                record.is_verified = True
                record.verified_at = timezone.now()
                record.verification_notes = 'Invoice validated against KRA registry.'
            else:
                record.is_verified = False
                record.verification_notes = 'Invoice not found or amount mismatch.'
            record.save()
            messages.success(request, 'Expense verification captured.')
            return redirect('expense_verification')
    else:
        form = ExpenseVerificationForm()
    checks = org.expense_checks.order_by('-id')[:10]
    return render(
        request,
        'core/expense_verification.html',
        {'org': org, 'form': form, 'checks': checks},
    )


def branches(request):
    org = get_active_org(request)
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        code = request.POST.get('code', '').strip()
        location = request.POST.get('location', '').strip()
        if name and code:
            Branch.objects.get_or_create(
                organization=org,
                code=code,
                defaults={'name': name, 'location': location},
            )
            messages.success(request, 'Branch added.')
        else:
            messages.warning(request, 'Branch name and code are required.')
        return redirect('branches')
    branch_list = org.branches.order_by('name')
    return render(request, 'core/branches.html', {'org': org, 'branches': branch_list})


def alerts(request):
    org = get_active_org(request)
    active_alerts = org.inventory_alerts.filter(resolved=False).order_by('-created_at')
    return render(request, 'core/alerts.html', {'org': org, 'alerts': active_alerts})


def resolve_alert(request, alert_id):
    org = get_active_org(request)
    alert = get_object_or_404(InventoryAlert, pk=alert_id, organization=org)
    alert.resolved = True
    alert.save(update_fields=['resolved'])
    messages.success(request, 'Alert resolved.')
    return redirect('alerts')


def invoice_detail(request, invoice_id):
    org = get_active_org(request)
    invoice = get_object_or_404(org.invoices.select_related('branch'), pk=invoice_id)
    return render(request, 'core/invoice_detail.html', {'org': org, 'invoice': invoice})


def invoice_pdf(request, invoice_id):
    org = get_active_org(request)
    invoice = get_object_or_404(org.invoices.select_related('branch'), pk=invoice_id)
    try:
        from io import BytesIO

        from reportlab.graphics import renderPDF
        from reportlab.graphics.barcode import qr
        from reportlab.graphics.shapes import Drawing
        from reportlab.lib import colors
        from reportlab.lib.utils import ImageReader
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.pdfgen import canvas
    except ImportError:
        return HttpResponse(
            'PDF engine not installed. Install reportlab to enable PDF invoices.',
            status=501,
        )

    def draw_value(label, value, x, y):
        pdf.setFont('Helvetica', 9)
        pdf.setFillColor(colors.grey)
        pdf.drawString(x, y, label)
        pdf.setFillColor(colors.black)
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawString(x, y - 12, value)

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf_title = (invoice.customer_name or 'Walk-in').strip() or 'Walk-in'
    pdf.setTitle(pdf_title)
    width, height = A4
    margin = 18 * mm
    footer_reserved = 55 * mm

    # Palette
    charcoal = colors.HexColor('#111214')
    slate = colors.HexColor('#4B5563')
    border = colors.HexColor('#C1121F')
    soft = colors.HexColor('#F5F6F8')
    accent = colors.HexColor('#C1121F')

    content_left = margin
    content_right = width - margin

    def draw_logo(logo_x, logo_y, logo_w, logo_h):
        logo_file = Path(settings.BASE_DIR) / 'static' / 'core' / 'logo.png'
        if logo_file.exists():
            try:
                pdf.drawImage(
                    ImageReader(str(logo_file)),
                    logo_x,
                    logo_y,
                    width=logo_w,
                    height=logo_h,
                    mask='auto',
                )
                return True
            except Exception:
                pass
        # fallback: simple red-black-red block
        steps = 30
        for i in range(steps):
            t = i / (steps - 1)
            if t < 0.5:
                tt = t / 0.5
                r = int(0xC1 + (0x0B - 0xC1) * tt)
                g = int(0x12 + (0x0B - 0x12) * tt)
                b = int(0x1F + (0x0D - 0x1F) * tt)
            else:
                tt = (t - 0.5) / 0.5
                r = int(0x0B + (0xC1 - 0x0B) * tt)
                g = int(0x0B + (0x12 - 0x0B) * tt)
                b = int(0x0D + (0x1F - 0x0D) * tt)
            pdf.setFillColor(colors.Color(r / 255, g / 255, b / 255))
            x = logo_x + (logo_w * i / steps)
            pdf.rect(x, logo_y, logo_w / steps + 0.2, logo_h, fill=1, stroke=0)
        pdf.setFillColor(colors.HexColor('#F4F4F6'))
        pdf.setFont('Helvetica-Bold', 9)
        pdf.drawCentredString(logo_x + (logo_w / 2), logo_y + (logo_h / 2) - 3, 'eTIMS')
        return False

    def draw_frame_and_header():
        # Thin border
        pdf.setStrokeColor(border)
        pdf.setLineWidth(1.5)
        pdf.rect(10 * mm, 10 * mm, width - 20 * mm, height - 20 * mm, fill=0, stroke=1)

        # Title block
        pdf.setFillColor(charcoal)
        pdf.setFont('Helvetica-Bold', 16)
        pdf.drawString(margin, height - 18 * mm, 'TAX INVOICE')
        pdf.setFont('Helvetica', 9)
        pdf.setFillColor(slate)
        pdf.drawString(margin, height - 24 * mm, f'Invoice #: {invoice.number}')
        pdf.drawString(margin, height - 29 * mm, f'Issued: {invoice.issued_at.strftime("%Y-%m-%d %H:%M")}')

        # Logo on right
        logo_w = 20 * mm
        logo_h = 20 * mm
        logo_x = width - margin - logo_w
        logo_y = height - 28 * mm
        draw_logo(logo_x, logo_y, logo_w, logo_h)

        # Accent underline
        pdf.setStrokeColor(accent)
        pdf.setLineWidth(2)
        pdf.line(margin, height - 34 * mm, width - margin, height - 34 * mm)

        return height - 40 * mm

    y = draw_frame_and_header()

    # Info cards
    card_h = 22 * mm
    card_gap = 8 * mm
    card_w = (content_right - content_left - card_gap) / 2
    card_y = y - card_h

    pdf.setFillColor(soft)
    pdf.roundRect(content_left, card_y, card_w, card_h, 6, fill=1, stroke=0)
    pdf.roundRect(content_left + card_w + card_gap, card_y, card_w, card_h, 6, fill=1, stroke=0)

    # Supplier
    pdf.setFillColor(charcoal)
    pdf.setFont('Helvetica-Bold', 11)
    pdf.drawString(content_left + 8, card_y + card_h - 10, 'Supplier')
    pdf.setFont('Helvetica', 9)
    pdf.setFillColor(slate)
    pdf.drawString(content_left + 8, card_y + card_h - 22, invoice.organization.name)
    pdf.drawString(content_left + 8, card_y + card_h - 32, f"PIN: {invoice.organization.pin}")
    pdf.drawString(content_left + 8, card_y + card_h - 42, f"Branch: {invoice.branch.code}")

    # Customer
    right_x = content_left + card_w + card_gap
    pdf.setFillColor(charcoal)
    pdf.setFont('Helvetica-Bold', 11)
    pdf.drawString(right_x + 8, card_y + card_h - 10, 'Customer')
    pdf.setFont('Helvetica', 9)
    pdf.setFillColor(slate)
    pdf.drawString(right_x + 8, card_y + card_h - 22, invoice.customer_name or 'Walk-in')
    pdf.drawString(right_x + 8, card_y + card_h - 32, f"PIN: {invoice.customer_pin or '-'}")
    pdf.drawString(right_x + 8, card_y + card_h - 42, f"Payment: {invoice.payment_status}")

    divider_y = card_y - 8 * mm
    pdf.setStrokeColor(colors.HexColor('#E2E8F0'))
    pdf.setLineWidth(1)
    pdf.line(margin, divider_y, width - margin, divider_y)

    # Items table header
    table_top = divider_y - 12 * mm
    table_left = content_left
    table_right = content_right
    table_width = table_right - table_left
    item_w = table_width * 0.52
    qty_w = table_width * 0.12
    unit_w = table_width * 0.18
    total_w = table_width * 0.18
    col_item = table_left + 4
    col_qty_right = table_left + item_w + qty_w - 4
    col_unit_right = table_left + item_w + qty_w + unit_w - 4
    col_total_right = table_right - 4

    def draw_table_header(header_y):
        pdf.setFillColor(soft)
        pdf.rect(table_left, header_y, table_width, 10 * mm, fill=1, stroke=0)
        pdf.setFillColor(charcoal)
        pdf.setFont('Helvetica-Bold', 9)
        pdf.drawString(col_item, header_y + 7, 'Item')
        pdf.drawRightString(col_qty_right, header_y + 7, 'Qty')
        pdf.drawRightString(col_unit_right, header_y + 7, 'Unit Price')
        pdf.drawRightString(col_total_right, header_y + 7, 'Line Total')
        pdf.setStrokeColor(colors.HexColor('#E2E8F0'))
        pdf.setLineWidth(0.6)
        pdf.line(table_left, header_y, table_right, header_y)
        pdf.line(table_left, header_y + 10 * mm, table_right, header_y + 10 * mm)
        pdf.line(table_left + item_w, header_y, table_left + item_w, header_y + 10 * mm)
        pdf.line(table_left + item_w + qty_w, header_y, table_left + item_w + qty_w, header_y + 10 * mm)
        pdf.line(table_left + item_w + qty_w + unit_w, header_y, table_left + item_w + qty_w + unit_w, header_y + 10 * mm)

    draw_table_header(table_top)

    # Items rows
    row_y = table_top - 8
    row_height = 6 * mm
    pdf.setFont('Helvetica', 9)
    subtotal = Decimal('0')
    vat_total = Decimal('0')
    row_index = 0
    for line in invoice.lines.select_related('item').all():
        if row_y < footer_reserved:
            pdf.showPage()
            y = draw_frame_and_header()
            cont_y = y - 4 * mm
            pdf.setFont('Helvetica-Bold', 10)
            pdf.setFillColor(charcoal)
            pdf.drawString(table_left, cont_y, 'Items (continued)')
            table_top = cont_y - 8 * mm
            draw_table_header(table_top)
            row_y = table_top - 8
            row_index = 0
        line_subtotal = line.quantity * line.unit_price
        line_tax = line_subtotal * (line.tax_rate / Decimal('100'))
        subtotal += line_subtotal
        vat_total += line_tax
        item_name = line.item.name
        if len(item_name) > 34:
            item_name = f"{item_name[:31]}..."
        if row_index % 2 == 0:
            pdf.setFillColor(colors.HexColor('#FAFBFC'))
            pdf.rect(table_left, row_y - 4, table_width, row_height, fill=1, stroke=0)
        pdf.setFillColor(charcoal)
        pdf.setFont('Helvetica', 9)
        pdf.drawString(col_item, row_y, item_name)
        pdf.drawRightString(col_qty_right, row_y, f"{line.quantity:g}")
        pdf.drawRightString(col_unit_right, row_y, f"{line.unit_price:g}")
        pdf.drawRightString(col_total_right, row_y, f"{line.line_total:g}")
        # Row separator
        pdf.setStrokeColor(colors.HexColor('#EEF1F5'))
        pdf.setLineWidth(0.4)
        pdf.line(table_left, row_y - 3, table_right, row_y - 3)
        row_y -= row_height
        row_index += 1

    # Totals block
    totals_y = max(row_y - 8 * mm, footer_reserved + 8 * mm)
    totals_w = 70 * mm
    totals_x = content_right - totals_w
    totals_h = 26 * mm
    pdf.setFillColor(soft)
    pdf.roundRect(totals_x, totals_y - 18, totals_w, totals_h, 6, fill=1, stroke=0)
    pdf.setFont('Helvetica', 9)
    pdf.setFillColor(slate)
    pdf.drawRightString(totals_x + totals_w - 6, totals_y + 4, f"Subtotal: {subtotal:g} KES")
    pdf.drawRightString(totals_x + totals_w - 6, totals_y - 8, f"VAT: {vat_total:g} KES")
    pdf.setFont('Helvetica-Bold', 12)
    pdf.setFillColor(charcoal)
    pdf.drawRightString(totals_x + totals_w - 6, totals_y - 20, f"Total: {invoice.total:g} KES")

    # QR code block (link to PDF)
    pdf_url = request.build_absolute_uri(reverse('invoice_pdf', args=[invoice.id]))
    qr_size = 26 * mm
    qr_widget = qr.QrCodeWidget(pdf_url)
    bounds = qr_widget.getBounds()
    scale_x = qr_size / (bounds[2] - bounds[0])
    scale_y = qr_size / (bounds[3] - bounds[1])
    qr_drawing = Drawing(qr_size, qr_size, transform=[scale_x, 0, 0, scale_y, 0, 0])
    qr_drawing.add(qr_widget)
    qr_x = margin
    qr_y = 18 * mm
    renderPDF.draw(qr_drawing, pdf, qr_x, qr_y)
    pdf.setFont('Helvetica', 8)
    pdf.setFillColor(slate)
    pdf.drawString(qr_x + qr_size + 6, qr_y + qr_size - 8, 'Scan for eTIMS payload')

    # Footer notes
    pdf.setFont('Helvetica', 8)
    pdf.setFillColor(slate)
    pdf.drawString(margin, 22 * mm, 'Thank you for your business. This is a system-generated tax invoice.')
    pdf.drawRightString(width - margin, 22 * mm, f"Powered by eTIMS · {invoice.organization.name}")
    pdf.setFillColor(colors.black)

    pdf.showPage()
    pdf.save()
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    safe_title = "".join(ch for ch in pdf_title if ch.isalnum() or ch in (" ", "-", "_")).strip() or invoice.number
    response['Content-Disposition'] = f'inline; filename="{safe_title}.pdf"'
    return response


def tenant_switch(request):
    if request.method == 'POST':
        org_id = request.POST.get('organization')
        branch_id = request.POST.get('branch')
        if org_id:
            request.session['active_org_id'] = int(org_id)
        if branch_id:
            request.session['active_branch_id'] = int(branch_id)
        messages.success(request, 'Active organization/branch updated.')
    return redirect('dashboard')


def stock_in_upload(request):
    org = get_active_org(request)
    if request.method == 'POST':
        form = StockInUploadForm(request.POST, request.FILES)
        form.fields['branch'].queryset = org.branches.all()
        if form.is_valid():
            batch = form.save(commit=False)
            batch.organization = org
            batch.save()
            if batch.source_image:
                text = extract_text(batch.source_image.path)
                batch.raw_ocr_text = text
                batch.save(update_fields=['raw_ocr_text'])
                for line in parse_lines(text):
                    batch.lines.create(**line)
                if not text:
                    messages.warning(request, 'OCR engine not available; no text extracted.')
            messages.success(request, 'Stock-in batch created. Review extracted lines.')
            return redirect('stock_in_review', batch_id=batch.id)
    else:
        form = StockInUploadForm()
        form.fields['branch'].queryset = org.branches.all()
    batches = org.stock_batches.order_by('-created_at')[:5]
    return render(
        request,
        'core/stock_in_upload.html',
        {'org': org, 'form': form, 'batches': batches},
    )


def stock_in_review(request, batch_id):
    org = get_active_org(request)
    batch = get_object_or_404(StockInBatch, pk=batch_id, organization=org)
    if request.method == 'POST':
        formset = StockInLineFormSet(request.POST, instance=batch)
        for form in formset:
            form.fields['item'].queryset = org.items.all()
        if formset.is_valid():
            formset.save()
            messages.success(request, 'Lines updated. Confirm to apply stock.')
            return redirect('stock_in_review', batch_id=batch.id)
    else:
        formset = StockInLineFormSet(instance=batch)
        for form in formset:
            form.fields['item'].queryset = org.items.all()
    return render(
        request,
        'core/stock_in_review.html',
        {'org': org, 'batch': batch, 'formset': formset},
    )


def stock_in_confirm(request, batch_id):
    org = get_active_org(request)
    batch = get_object_or_404(StockInBatch, pk=batch_id, organization=org)
    if batch.status == 'CONFIRMED':
        messages.info(request, 'Batch already confirmed.')
        return redirect('stock_in_review', batch_id=batch.id)
    for line in batch.lines.all():
        item = line.item or org.items.filter(name__iexact=line.item_name).first()
        if not item:
            item = Item.objects.create(
                organization=org,
                name=line.item_name,
                class_code='UNCAT',
                unit='EA',
                is_onboarded=False,
            )
        line.item = item
        line.save(update_fields=['item'])
        ledger, _ = item.stock_ledgers.get_or_create(
            organization=org,
            branch=batch.branch or org.branches.first(),
            defaults={'quantity_on_hand': 0},
        )
        ledger.quantity_on_hand = ledger.quantity_on_hand + line.quantity
        ledger.save(update_fields=['quantity_on_hand', 'updated_at'])
    batch.status = 'CONFIRMED'
    batch.save(update_fields=['status'])
    messages.success(request, 'Stock-in applied to inventory.')
    return redirect('inventory')


def react_demo(request):
    return render(request, 'core/react_app.html')
