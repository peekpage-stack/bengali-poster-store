"""
Order Documents Service (Invoices & Packing Slips)
--------------------------------------------------
Generates structured JSON payloads and clean, self-contained printable HTML
documents for Customer Invoices and Warehouse Packing Slips.
"""

from decimal import Decimal
from django.utils import timezone
from django.utils.html import escape as e


def get_invoice_data(order):
    """
    Constructs comprehensive invoice data for an order.
    """
    created_date = order.created_at or timezone.now()
    store_cfg = None
    try:
        from apps.site_content.models import StoreSettings
        store_cfg = StoreSettings.get_solo()
    except Exception:
        pass

    invoice_prefix = (store_cfg.invoice_prefix if store_cfg else None) or 'INV-'
    invoice_number = f"{invoice_prefix}{order.id}-{created_date.strftime('%Y%m%d')}"

    items_list = []
    items_subtotal = Decimal('0.00')

    for item in order.items.select_related('poster').all():
        line_total = (
            Decimal(str(item.total_price))
            if getattr(item, 'total_price', None) is not None
            else Decimal(str(item.price)) * Decimal(str(item.quantity))
        )
        items_subtotal += line_total

        poster_sku = getattr(item.poster, 'sku', '') if item.poster else ''
        if not poster_sku and item.poster_id:
            poster_sku = f"PST-{item.poster_id:04d}"

        items_list.append({
            'item_id': item.id,
            'title': item.poster_title or (item.poster.title if item.poster else 'Art Print Poster'),
            'bengali_title': getattr(item.poster, 'bengali_title', '') if item.poster else '',
            'sku': poster_sku,
            'size': item.size,
            'frame_type': item.frame_type,
            'pricing_mode': getattr(item, 'pricing_mode', 'STANDARD') or 'STANDARD',
            'quantity': item.quantity,
            'regular_unit_price': float(item.regular_unit_price) if getattr(item, 'regular_unit_price', None) is not None else float(item.price),
            'unit_price': float(item.price),
            'applied_tier_label': getattr(item, 'applied_tier_label', '') or '',
            'bulk_savings': float(getattr(item, 'discount_amount', 0) or 0),
            'line_total': float(line_total),
        })

    tax_amount = float(order.tax_amount or 0)
    shipping_charge = float(order.shipping_charge or 0)
    discount_amount = float(order.discount_amount or 0)
    grand_total = float(order.total_amount)

    customer_user = getattr(order, 'user', None)
    customer_email = customer_user.email if customer_user else ''
    customer_name = customer_user.full_name if customer_user else order.full_name

    return {
        'invoice_number': invoice_number,
        'order_id': order.id,
        'created_at': created_date.isoformat(),
        'created_at_formatted': created_date.strftime('%d %B %Y, %I:%M %p'),
        'order_status': order.status,
        'order_status_display': order.get_status_display(),
        'payment_status': getattr(order, 'payment_status', 'PENDING'),
        'payment_status_display': getattr(order, 'get_payment_status_display', lambda: 'Pending')(),
        'payment_method': getattr(order, 'payment_method', 'COD') or 'COD',
        'courier_name': order.courier_name or '',
        'tracking_number': order.tracking_number or '',
        'seller': {
            'name': (store_cfg.store_name if store_cfg and store_cfg.store_name else 'PeekPage Atelier (পিকপেজ অ্যাটেলিয়ার)'),
            'tagline': (store_cfg.store_tagline if store_cfg and store_cfg.store_tagline else 'Authentic Bengali Art & Literary Cinema Posters'),
            'address': (store_cfg.store_address if store_cfg and store_cfg.store_address else 'College Street, Boi Para, Kolkata - 700073, West Bengal'),
            'support_email': (store_cfg.contact_email if store_cfg and store_cfg.contact_email else 'support@peekpage.in'),
            'phone': (store_cfg.contact_phone if store_cfg and store_cfg.contact_phone else '+91 98765 43210'),
            'gstin': (store_cfg.gst_number if store_cfg and store_cfg.gst_enabled else ''),
        },
        'customer': {
            'customer_id': customer_user.id if customer_user else None,
            'name': customer_name,
            'email': customer_email,
            'phone': order.phone,
        },
        'billing_address': {
            'recipient': order.full_name,
            'address': getattr(order, 'billing_address', '') or order.address,
            'city': order.city,
            'pincode': order.pincode,
            'phone': order.phone,
        },
        'shipping_address': {
            'recipient': order.full_name,
            'address': order.address,
            'city': order.city,
            'pincode': order.pincode,
            'phone': order.phone,
        },
        'items': items_list,
        'financials': {
            'subtotal': float(items_subtotal),
            'discount_amount': discount_amount,
            'coupon_code': order.coupon_code or '',
            'shipping_charge': shipping_charge,
            'tax_amount': tax_amount,
            'grand_total': grand_total,
            'currency': 'INR',
            'currency_symbol': '₹',
        },
    }


def render_invoice_html(data):
    """
    Renders a print-ready, high-resolution HTML invoice with strict HTML escaping.
    """
    items_rows = "".join(
        f"""
        <tr style="border-bottom: 1px solid #e5e0d8;">
            <td style="padding: 10px 12px; font-size: 13px;">
                <div style="font-weight: 600; color: #1e1915;">{e(item['title'])}</div>
                {f'<div style="font-size: 11px; color: #c2652a; font-family: sans-serif;">{e(item["bengali_title"])}</div>' if item['bengali_title'] else ''}
                <div style="font-size: 11px; color: #78716c; margin-top: 2px;">
                    SKU: {e(item['sku'])} • Size: {e(item['size'])} • Frame: {e(item['frame_type'])}{f" • Tier: {e(item['applied_tier_label'])}" if item.get('applied_tier_label') else ''}
                </div>
            </td>
            <td style="padding: 10px 12px; text-align: center; font-size: 13px;">{int(item['quantity'])}</td>
            <td style="padding: 10px 12px; text-align: right; font-size: 13px;">
                ₹{float(item['unit_price']):.2f}
                {f"<div style='font-size: 10px; color: #15803d;'>Saved ₹{float(item['bulk_savings']):.2f}</div>" if float(item.get('bulk_savings', 0)) > 0 else ''}
            </td>
            <td style="padding: 10px 12px; text-align: right; font-weight: 600; font-size: 13px;">₹{float(item['line_total']):.2f}</td>
        </tr>
        """
        for item in data['items']
    )

    f = data['financials']
    payment_color = '#15803d' if data['payment_status'] == 'PAID' else '#b45309'

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>Invoice {e(data['invoice_number'])} - PeekPage Atelier</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            color: #1e1915;
            background: #ffffff;
            margin: 0;
            padding: 30px;
        }}
        .invoice-box {{
            max-width: 820px;
            margin: auto;
            border: 1px solid #e5e0d8;
            padding: 36px;
            border-radius: 8px;
            box-shadow: 0 2px 12px rgba(0,0,0,0.04);
        }}
        @media print {{
            body {{ padding: 0; background: none; }}
            .invoice-box {{ border: none; box-shadow: none; padding: 0; }}
            .no-print {{ display: none !important; }}
        }}
        .header {{ display: flex; justify-content: space-between; border-bottom: 2px solid #1e1915; padding-bottom: 20px; }}
        .brand-title {{ font-family: "Georgia", serif; font-size: 26px; font-weight: bold; margin: 0; }}
        .brand-sub {{ color: #c2652a; font-size: 12px; font-weight: 600; margin-top: 4px; }}
        .badge {{
            display: inline-block;
            padding: 4px 10px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: bold;
            text-transform: uppercase;
        }}
        .table {{ width: 100%; border-collapse: collapse; margin-top: 24px; }}
        .table th {{ background: #faf7f2; border-bottom: 2px solid #e5e0d8; padding: 10px 12px; font-size: 12px; text-align: left; color: #57534e; }}
    </style>
</head>
<body>
    <div class="no-print" style="max-width: 820px; margin: 0 auto 16px auto; text-align: right;">
        <button onclick="window.print()" style="background: #c2652a; color: white; border: none; padding: 10px 20px; border-radius: 6px; font-weight: bold; cursor: pointer; font-size: 13px;">
            🖨️ Print Invoice
        </button>
    </div>

    <div class="invoice-box">
        <div class="header">
            <div>
                <h1 class="brand-title">{e(data['seller']['name'])}</h1>
                <div class="brand-sub">{e(data['seller']['tagline'])}</div>
                <div style="font-size: 12px; color: #78716c; margin-top: 8px; line-height: 1.4;">
                    {e(data['seller']['address'])}<br>
                    Email: {e(data['seller']['support_email'])} | Phone: {e(data['seller']['phone'])}<br>
                    GSTIN: {e(data['seller']['gstin'])}
                </div>
            </div>
            <div style="text-align: right;">
                <div style="font-size: 18px; font-weight: bold; color: #1e1915;">TAX INVOICE</div>
                <div style="font-size: 13px; font-weight: 600; margin-top: 4px; color: #57534e;">#{e(data['invoice_number'])}</div>
                <div style="font-size: 12px; color: #78716c; margin-top: 4px;">Date: {e(data['created_at_formatted'])}</div>
                <div style="margin-top: 8px;">
                    <span class="badge" style="background: {payment_color}20; color: {payment_color}; border: 1px solid {payment_color}40;">
                        Payment: {e(data['payment_status_display'])} ({e(data['payment_method'])})
                    </span>
                </div>
                <div style="font-size: 11px; color: #78716c; margin-top: 4px;">
                    Order Status: <strong>{e(data['order_status_display'])}</strong>
                </div>
            </div>
        </div>

        <div style="display: flex; justify-content: space-between; margin-top: 24px; font-size: 12px; line-height: 1.5;">
            <div style="width: 48%; background: #faf7f2; padding: 14px; border-radius: 6px; border: 1px solid #e5e0d8;">
                <div style="font-weight: bold; text-transform: uppercase; color: #78716c; margin-bottom: 6px; font-size: 11px;">Billed To</div>
                <div style="font-weight: 600; font-size: 13px; color: #1e1915;">{e(data['billing_address']['recipient'])}</div>
                <div>{e(data['billing_address']['address'])}</div>
                <div>{e(data['billing_address']['city'])} - {e(data['billing_address']['pincode'])}</div>
                <div style="margin-top: 4px; color: #78716c;">Phone: {e(data['billing_address']['phone'])}</div>
                {f'<div style="color: #78716c;">Email: {e(data["customer"]["email"])}</div>' if data['customer']['email'] else ''}
            </div>

            <div style="width: 48%; background: #faf7f2; padding: 14px; border-radius: 6px; border: 1px solid #e5e0d8;">
                <div style="font-weight: bold; text-transform: uppercase; color: #78716c; margin-bottom: 6px; font-size: 11px;">Shipped To</div>
                <div style="font-weight: 600; font-size: 13px; color: #1e1915;">{e(data['shipping_address']['recipient'])}</div>
                <div>{e(data['shipping_address']['address'])}</div>
                <div>{e(data['shipping_address']['city'])} - {e(data['shipping_address']['pincode'])}</div>
                <div style="margin-top: 4px; color: #78716c;">Phone: {e(data['shipping_address']['phone'])}</div>
                {f'<div style="color: #c2652a; font-weight: 500; margin-top: 4px;">Courier: {e(data["courier_name"])} (AWB: {e(data["tracking_number"])})</div>' if data['tracking_number'] else ''}
            </div>
        </div>

        <table class="table">
            <thead>
                <tr>
                    <th>Item Description</th>
                    <th style="text-align: center; width: 60px;">Qty</th>
                    <th style="text-align: right; width: 100px;">Unit Price</th>
                    <th style="text-align: right; width: 110px;">Amount</th>
                </tr>
            </thead>
            <tbody>
                {items_rows}
            </tbody>
        </table>

        <div style="display: flex; justify-content: flex-end; margin-top: 20px;">
            <div style="width: 280px; font-size: 13px; line-height: 1.8;">
                <div style="display: flex; justify-content: space-between; border-bottom: 1px solid #e5e0d8; padding-bottom: 4px;">
                    <span style="color: #78716c;">Items Subtotal:</span>
                    <span>₹{float(f['subtotal']):.2f}</span>
                </div>
                {f'''<div style="display: flex; justify-content: space-between; border-bottom: 1px solid #e5e0d8; padding-bottom: 4px; color: #15803d;">
                    <span>Discount ({e(f["coupon_code"]) or "Promotional"}):</span>
                    <span>-₹{float(f["discount_amount"]):.2f}</span>
                </div>''' if f['discount_amount'] > 0 else ''}
                <div style="display: flex; justify-content: space-between; border-bottom: 1px solid #e5e0d8; padding-bottom: 4px;">
                    <span style="color: #78716c;">Shipping Fee:</span>
                    <span>{f"₹{float(f['shipping_charge']):.2f}" if f['shipping_charge'] > 0 else "Free"}</span>
                </div>
                {f'''<div style="display: flex; justify-content: space-between; border-bottom: 1px solid #e5e0d8; padding-bottom: 4px;">
                    <span style="color: #78716c;">Tax / GST:</span>
                    <span>₹{float(f["tax_amount"]):.2f}</span>
                </div>''' if f['tax_amount'] > 0 else ''}
                <div style="display: flex; justify-content: space-between; padding-top: 8px; font-weight: bold; font-size: 16px; color: #1e1915;">
                    <span>Grand Total:</span>
                    <span>₹{float(f['grand_total']):.2f}</span>
                </div>
            </div>
        </div>

        <div style="margin-top: 40px; padding-top: 16px; border-top: 1px dashed #e5e0d8; text-align: center; font-size: 11px; color: #a8a29e;">
            Thank you for supporting Bengali cultural art and literature! • For queries, email us at {e(data['seller']['support_email'])}<br>
            This is a computer-generated invoice and requires no physical signature.
        </div>
    </div>
</body>
</html>
"""
    return html


def get_packing_slip_data(order):
    """
    Constructs warehouse dispatch packing slip data for an order.
    """
    now = timezone.now()
    slip_number = f"PACK-{order.id}"

    items_list = []
    for item in order.items.select_related('poster').all():
        poster_sku = getattr(item.poster, 'sku', '') if item.poster else ''
        if not poster_sku and item.poster_id:
            poster_sku = f"PST-{item.poster_id:04d}"

        items_list.append({
            'item_id': item.id,
            'title': item.poster_title or (item.poster.title if item.poster else 'Art Print Poster'),
            'bengali_title': getattr(item.poster, 'bengali_title', '') if item.poster else '',
            'sku': poster_sku,
            'size': item.size,
            'frame_type': item.frame_type,
            'pricing_mode': getattr(item, 'pricing_mode', 'STANDARD') or 'STANDARD',
            'quantity': item.quantity,
        })

    return {
        'slip_number': slip_number,
        'order_id': order.id,
        'order_created_at': order.created_at.strftime('%d %B %Y') if order.created_at else '',
        'print_date': now.strftime('%d %b %Y, %H:%M'),
        'courier_name': order.courier_name or 'Unassigned',
        'tracking_number': order.tracking_number or 'Unassigned',
        'tracking_url': getattr(order, 'tracking_url', '') or '',
        'recipient': {
            'name': order.full_name,
            'phone': order.phone,
            'address': order.address,
            'city': order.city,
            'pincode': order.pincode,
        },
        'delivery_notes': order.delivery_notes or '',
        'internal_notes': order.internal_notes or '',
        'items': items_list,
        'total_items_count': sum(item['quantity'] for item in items_list),
    }


def render_packing_slip_html(data):
    """
    Renders a warehouse dispatch packing slip with checklist checkboxes and strict HTML escaping.
    """
    rows = "".join(
        f"""
        <tr style="border-bottom: 1px solid #d6d3d1;">
            <td style="padding: 12px; text-align: center; width: 40px;">
                <div style="width: 18px; height: 18px; border: 2px solid #44403c; border-radius: 3px; margin: auto;"></div>
            </td>
            <td style="padding: 12px; font-size: 13px;">
                <div style="font-weight: 600; color: #1c1917;">{e(item['title'])}</div>
                {f'<div style="font-size: 11px; color: #78716c;">{e(item["bengali_title"])}</div>' if item['bengali_title'] else ''}
                <div style="font-size: 11px; color: #44403c; margin-top: 3px;">
                    <strong>SKU:</strong> {e(item['sku'])} • <strong>Size:</strong> {e(item['size'])} • <strong>Frame:</strong> {e(item['frame_type'])}
                </div>
            </td>
            <td style="padding: 12px; text-align: center; font-size: 15px; font-weight: bold; width: 70px;">
                {int(item['quantity'])}
            </td>
        </tr>
        """
        for item in data['items']
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>Packing Slip {e(data['slip_number'])} - Order #{int(data['order_id'])}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
            color: #1c1917;
            background: #ffffff;
            margin: 0;
            padding: 30px;
        }}
        .slip-box {{
            max-width: 800px;
            margin: auto;
            border: 2px solid #292524;
            padding: 32px;
            border-radius: 6px;
        }}
        @media print {{
            body {{ padding: 0; }}
            .slip-box {{ border: none; padding: 0; }}
            .no-print {{ display: none !important; }}
        }}
        .header {{ display: flex; justify-content: space-between; border-bottom: 2px solid #292524; padding-bottom: 16px; }}
        .table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
        .table th {{ background: #f5f5f4; border-bottom: 2px solid #a8a29e; padding: 10px 12px; font-size: 12px; text-align: left; color: #44403c; }}
    </style>
</head>
<body>
    <div class="no-print" style="max-width: 800px; margin: 0 auto 16px auto; text-align: right;">
        <button onclick="window.print()" style="background: #292524; color: white; border: none; padding: 10px 20px; border-radius: 6px; font-weight: bold; cursor: pointer; font-size: 13px;">
            🖨️ Print Packing Slip
        </button>
    </div>

    <div class="slip-box">
        <div class="header">
            <div>
                <h1 style="font-size: 22px; font-weight: bold; margin: 0; text-transform: uppercase;">WAREHOUSE PACKING SLIP</h1>
                <div style="font-size: 12px; color: #78716c; margin-top: 4px;">PeekPage Atelier Fulfillment Center</div>
            </div>
            <div style="text-align: right;">
                <div style="font-size: 18px; font-weight: bold;">Order #{int(data['order_id'])}</div>
                <div style="font-size: 12px; color: #57534e; margin-top: 2px;">Slip: {e(data['slip_number'])}</div>
                <div style="font-size: 11px; color: #78716c; margin-top: 2px;">Print Time: {e(data['print_date'])}</div>
            </div>
        </div>

        <div style="display: flex; justify-content: space-between; margin-top: 20px; font-size: 13px; line-height: 1.5;">
            <div style="width: 55%; border: 1px solid #d6d3d1; padding: 12px; border-radius: 4px; background: #fafaf9;">
                <div style="font-size: 10px; font-weight: bold; text-transform: uppercase; color: #78716c; margin-bottom: 4px;">Deliver To</div>
                <div style="font-size: 15px; font-weight: bold;">{e(data['recipient']['name'])}</div>
                <div>{e(data['recipient']['address'])}</div>
                <div>{e(data['recipient']['city'])} - {e(data['recipient']['pincode'])}</div>
                <div style="margin-top: 4px; font-weight: 600;">Phone: {e(data['recipient']['phone'])}</div>
            </div>

            <div style="width: 40%; border: 1px solid #d6d3d1; padding: 12px; border-radius: 4px; background: #fafaf9;">
                <div style="font-size: 10px; font-weight: bold; text-transform: uppercase; color: #78716c; margin-bottom: 4px;">Shipment Details</div>
                <div><strong>Courier:</strong> {e(data['courier_name'])}</div>
                <div><strong>AWB / Tracking:</strong> {e(data['tracking_number'])}</div>
                <div style="margin-top: 6px; font-size: 12px;"><strong>Total Units:</strong> {int(data['total_items_count'])} items</div>
                {f'<div style="margin-top: 4px; font-size: 11px; color: #b45309;"><strong>Customer Note:</strong> {e(data["delivery_notes"])}</div>' if data['delivery_notes'] else ''}
            </div>
        </div>

        {f'''<div style="margin-top: 12px; border: 1px dashed #d6d3d1; padding: 8px 12px; font-size: 11px; color: #57534e; background: #fffbeb;">
            <strong>Internal Fulfillment Note:</strong> {e(data['internal_notes'])}
        </div>''' if data['internal_notes'] else ''}

        <table class="table">
            <thead>
                <tr>
                    <th style="text-align: center; width: 40px;">Check</th>
                    <th>Product & Specification</th>
                    <th style="text-align: center; width: 70px;">Quantity</th>
                </tr>
            </thead>
            <tbody>
                {rows}
            </tbody>
        </table>

        <div style="display: flex; justify-content: space-between; margin-top: 36px; padding-top: 20px; border-top: 1px solid #a8a29e; font-size: 12px;">
            <div style="width: 40%;">
                <div style="margin-bottom: 30px; color: #78716c;">Packed By (Signature):</div>
                <div style="border-bottom: 1px solid #000; width: 180px;"></div>
            </div>
            <div style="width: 40%;">
                <div style="margin-bottom: 30px; color: #78716c;">Quality Inspected By (Signature):</div>
                <div style="border-bottom: 1px solid #000; width: 180px;"></div>
            </div>
        </div>
    </div>
</body>
</html>
"""
    return html
