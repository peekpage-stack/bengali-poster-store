"""
Non-GST PDF Invoice Generator (ReportLab)
-----------------------------------------
Generates selectable-text, A4, multi-page customer invoices strictly from
persisted PostgreSQL order snapshots. Never recalculates old orders using
current global prices and NEVER labels the document as a GST Tax Invoice.
"""

from io import BytesIO
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# PeekPage brand palette (Warm Archival Museum Paper)
TERRACOTTA = colors.HexColor('#c2652a')
CHARCOAL = colors.HexColor('#3a302a')
CRIMSON = colors.HexColor('#8c3c3c')
MUTED = colors.HexColor('#6b6159')
CREAM_BG = colors.HexColor('#faf5ee')
LINE_COLOR = colors.HexColor('#e5ddd0')
EMERALD = colors.HexColor('#15803d')


def _fmt_inr(value):
    try:
        num = float(value or 0)
    except (TypeError, ValueError):
        num = 0.0
    return f"Rs. {num:,.2f}"


def _p(text, style):
    return Paragraph(xml_escape(str(text or '')), style)


def generate_invoice_pdf_bytes(invoice_data):
    """
    Renders a professional, selectable-text A4 Non-GST PDF invoice from `get_invoice_data(order)`.
    Returns raw PDF bytes.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"PeekPage Invoice {invoice_data.get('order_number') or invoice_data.get('invoice_number')}",
        author='PeekPage',
        subject='Order Invoice / Bill of Supply (Non-GST)',
    )

    styles = getSampleStyleSheet()
    s_brand = ParagraphStyle('Brand', parent=styles['Title'], fontName='Helvetica-Bold', fontSize=22, textColor=CHARCOAL, alignment=0, spaceAfter=2)
    s_sub = ParagraphStyle('Sub', parent=styles['Normal'], fontName='Helvetica', fontSize=8.5, textColor=TERRACOTTA, leading=11)
    s_doc_title = ParagraphStyle('DocTitle', parent=styles['Heading2'], fontName='Helvetica-Bold', fontSize=12, textColor=CHARCOAL, alignment=2, spaceAfter=2)
    s_meta = ParagraphStyle('Meta', parent=styles['Normal'], fontName='Helvetica', fontSize=8.5, textColor=CHARCOAL, leading=12)
    s_meta_r = ParagraphStyle('MetaR', parent=s_meta, alignment=2)
    s_label = ParagraphStyle('Label', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=8, textColor=MUTED, leading=10, spaceAfter=2)
    s_item = ParagraphStyle('Item', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=8.8, textColor=CHARCOAL, leading=11)
    s_item_sub = ParagraphStyle('ItemSub', parent=styles['Normal'], fontName='Helvetica', fontSize=7.5, textColor=MUTED, leading=10)
    s_num = ParagraphStyle('Num', parent=styles['Normal'], fontName='Helvetica', fontSize=8.5, textColor=CHARCOAL, alignment=2, leading=11)
    s_num_bold = ParagraphStyle('NumB', parent=s_num, fontName='Helvetica-Bold')
    s_center = ParagraphStyle('Center', parent=styles['Normal'], fontName='Helvetica', fontSize=8.5, textColor=CHARCOAL, alignment=1, leading=11)
    s_note = ParagraphStyle('Note', parent=styles['Normal'], fontName='Helvetica', fontSize=7.8, textColor=MUTED, leading=11)
    s_total = ParagraphStyle('Total', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=10.5, textColor=TERRACOTTA, alignment=2)

    seller = invoice_data.get('seller', {})
    customer = invoice_data.get('customer', {})
    shipping = invoice_data.get('shipping_address', {})
    billing = invoice_data.get('billing_address', {})
    fin = invoice_data.get('financials', {})
    order_number = invoice_data.get('order_number') or str(invoice_data.get('order_id', ''))

    story = []

    # --- Header Banner ---
    header_left = [
        _p(seller.get('name') or 'PeekPage', s_brand),
        _p(seller.get('address') or 'Grand Trunk Road, Rishra 712248, West Bengal, India', s_meta),
        _p(f"Support: {seller.get('support_email') or 'peekpagewebsite@gmail.com'}", s_sub),
    ]
    if seller.get('phone'):
        header_left.append(_p(f"Phone: {seller['phone']}", s_item_sub))

    header_right = [
        _p('INVOICE / BILL OF SUPPLY', s_doc_title),
        _p('Non-GST Document', s_sub if False else ParagraphStyle('NonGst', parent=s_meta_r, fontName='Helvetica-Bold', fontSize=8, textColor=CRIMSON)),
        Spacer(1, 3 * mm),
        _p(f"Order ID: {order_number}", ParagraphStyle('OrdId', parent=s_meta_r, fontName='Helvetica-Bold', fontSize=9.5, textColor=CHARCOAL)),
        _p(f"Invoice No: {invoice_data.get('invoice_number', '')}", s_meta_r),
        _p(f"Order Date: {invoice_data.get('created_at_formatted', '')}", s_meta_r),
        _p(f"Invoice Date: {invoice_data.get('generated_at_formatted', '')}", s_meta_r),
    ]

    header_tbl = Table([[header_left, header_right]], colWidths=[102 * mm, 76 * mm])
    header_tbl.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(header_tbl)
    story.append(HRFlowable(width='100%', thickness=1.5, color=CHARCOAL, spaceAfter=6 * mm))

    # --- Customer & Payment Info Grid ---
    cust_block = [
        _p('CUSTOMER & DELIVERY ADDRESS', s_label),
        _p(shipping.get('recipient') or customer.get('name') or 'Customer', s_item),
        _p(shipping.get('address') or '', s_meta),
        _p(f"{shipping.get('city', '')}{', ' + shipping['state'] if shipping.get('state') else ''} - {shipping.get('pincode', '')}", s_meta),
        _p(f"Phone: {shipping.get('phone') or customer.get('phone') or '—'}", s_item_sub),
    ]
    if customer.get('email'):
        cust_block.append(_p(f"Email: {customer['email']}", s_item_sub))
    if billing.get('address') and billing.get('address') != shipping.get('address'):
        cust_block.append(Spacer(1, 2 * mm))
        cust_block.append(_p('BILLING ADDRESS', s_label))
        cust_block.append(_p(f"{billing.get('address')}, {billing.get('city', '')} - {billing.get('pincode', '')}", s_item_sub))

    pay_status = str(invoice_data.get('payment_status') or 'PENDING').upper()
    pay_block = [
        _p('PAYMENT & ORDER STATUS', s_label),
        _p(f"Order Status: {invoice_data.get('order_status_display') or invoice_data.get('order_status')}", s_meta),
        _p(f"Payment Status: {invoice_data.get('payment_status_display') or pay_status}", ParagraphStyle(
            'PaySt', parent=s_meta, fontName='Helvetica-Bold',
            textColor=EMERALD if pay_status == 'PAID' else TERRACOTTA,
        )),
        _p(f"Payment Method: {invoice_data.get('payment_method') or 'COD'}", s_meta),
    ]
    if invoice_data.get('transaction_reference'):
        pay_block.append(_p(f"Transaction Ref: {invoice_data['transaction_reference']}", s_item_sub))
    if invoice_data.get('courier_name'):
        pay_block.append(_p(f"Courier: {invoice_data['courier_name']}", s_item_sub))
    if invoice_data.get('tracking_number'):
        pay_block.append(_p(f"Tracking No: {invoice_data['tracking_number']}", s_item_sub))

    info_tbl = Table([[cust_block, pay_block]], colWidths=[106 * mm, 72 * mm])
    info_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), CREAM_BG),
        ('BOX', (0, 0), (-1, -1), 0.7, LINE_COLOR),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, LINE_COLOR),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
    ]))
    story.append(info_tbl)
    story.append(Spacer(1, 6 * mm))

    # --- Line Items Table (Repeats Header Across Pages) ---
    th_style = ParagraphStyle('TH', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=8, textColor=CHARCOAL)
    th_r = ParagraphStyle('THR', parent=th_style, alignment=2)
    th_c = ParagraphStyle('THC', parent=th_style, alignment=1)

    rows = [[
        _p('ITEM DESCRIPTION', th_style),
        _p('CONFIG', th_style),
        _p('QTY', th_c),
        _p('UNIT PRICE', th_r),
        _p('SUBTOTAL', th_r),
    ]]

    for item in invoice_data.get('items', []):
        title = item.get('title') or 'Poster'
        is_bundle = bool(item.get('is_bundle'))
        is_merch = item.get('product_type') == 'MERCHANDISE'
        prefix = '[Collection Bundle] ' if is_bundle else ('[Merchandise] ' if is_merch else '')
        desc_parts = [_p(f"{prefix}{title}", s_item)]
        if item.get('sku'):
            desc_parts.append(_p(f"SKU: {item['sku']}", s_item_sub))
        if item.get('collection_name') and not is_bundle:
            desc_parts.append(_p(f"Collection: {item['collection_name']}", s_item_sub))
        if item.get('materials_snapshot'):
            desc_parts.append(_p(f"Materials: {item['materials_snapshot']}", s_item_sub))
        if is_bundle and item.get('bundle_products'):
            names = ', '.join(bp.get('title', '') for bp in item['bundle_products'] if bp.get('title'))
            if names:
                desc_parts.append(_p(f"Includes: {names}", s_item_sub))

        if is_merch:
            cfg_lines = [str(item.get('size') or 'Standard')]
        else:
            cfg_lines = [f"Size: {item.get('size', 'A4')}"]
            if item.get('dimensions'):
                cfg_lines.append(item['dimensions'])
            cfg_lines.append(
                f"Framed ({item.get('frame_type') or 'Standard Frame'})"
                if item.get('is_framed') else 'Unframed'
            )
            if item.get('applied_tier_label'):
                cfg_lines.append(str(item['applied_tier_label']))

        unit_cell = [_p(_fmt_inr(item.get('unit_price', 0)), s_num)]
        if float(item.get('regular_unit_price', 0) or 0) > float(item.get('unit_price', 0) or 0):
            unit_cell.insert(0, _p(f"Reg. {_fmt_inr(item['regular_unit_price'])}", s_item_sub))
        if float(item.get('bulk_savings', 0) or 0) > 0:
            unit_cell.append(_p(f"Saved {_fmt_inr(item['bulk_savings'])}", ParagraphStyle('Sav', parent=s_item_sub, alignment=2, textColor=EMERALD)))

        rows.append([
            desc_parts,
            _p('\n'.join(cfg_lines), s_item_sub),
            _p(str(int(item.get('quantity', 1))), s_center),
            unit_cell,
            _p(_fmt_inr(item.get('line_total', 0)), s_num_bold),
        ])

    items_tbl = Table(rows, colWidths=[72 * mm, 42 * mm, 14 * mm, 25 * mm, 25 * mm], repeatRows=1)
    items_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), CREAM_BG),
        ('LINEABOVE', (0, 0), (-1, 0), 1, CHARCOAL),
        ('LINEBELOW', (0, 0), (-1, 0), 1, CHARCOAL),
        ('LINEBELOW', (0, 1), (-1, -1), 0.5, LINE_COLOR),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(items_tbl)
    story.append(Spacer(1, 6 * mm))

    # --- Billing Summary ---
    sum_rows = []
    prod_sub = float(fin.get('product_subtotal', fin.get('subtotal', 0)) or 0)
    merch_sub = float(fin.get('merchandise_subtotal', 0) or 0)
    bundle_sub = float(fin.get('bundle_subtotal', 0) or 0)
    if bundle_sub > 0 or merch_sub > 0:
        if prod_sub > 0:
            sum_rows.append([_p('Poster Subtotal', s_meta), _p(_fmt_inr(prod_sub), s_num)])
        if merch_sub > 0:
            sum_rows.append([_p('Merchandise Subtotal', s_meta), _p(_fmt_inr(merch_sub), s_num)])
        if bundle_sub > 0:
            sum_rows.append([_p('Collection Bundle Subtotal', s_meta), _p(_fmt_inr(bundle_sub), s_num)])
    else:
        sum_rows.append([_p('Subtotal', s_meta), _p(_fmt_inr(fin.get('subtotal', 0)), s_num)])

    bulk_disc = float(fin.get('bulk_savings', 0) or 0)
    if bulk_disc > 0:
        sum_rows.append([_p('Bulk Discount (Included)', ParagraphStyle('BS', parent=s_meta, textColor=EMERALD)), _p(f"-{_fmt_inr(bulk_disc)}", ParagraphStyle('BSV', parent=s_num, textColor=EMERALD))])

    coupon_disc = float(fin.get('discount_amount', 0) or 0)
    if coupon_disc > 0:
        code = f" ({fin['coupon_code']})" if fin.get('coupon_code') else ''
        sum_rows.append([_p(f'Coupon Discount{code}', s_meta), _p(f"-{_fmt_inr(coupon_disc)}", ParagraphStyle('CD', parent=s_num, textColor=EMERALD))])

    sum_rows.append([_p('Shipping Charge', s_meta), _p(_fmt_inr(fin.get('shipping_charge', 0)), s_num)])

    tax_amt = float(fin.get('tax_amount', 0) or 0)
    if tax_amt > 0:
        sum_rows.append([_p('Applicable Tax', s_meta), _p(_fmt_inr(tax_amt), s_num)])

    sum_rows.append([_p('Final Amount Payable', ParagraphStyle('TotL', parent=s_meta, fontName='Helvetica-Bold', fontSize=10)), _p(_fmt_inr(fin.get('grand_total', 0)), s_total)])
    sum_rows.append([_p('Amount Paid', s_item_sub), _p(_fmt_inr(fin.get('amount_paid', 0)), s_num)])

    sum_tbl = Table(sum_rows, colWidths=[56 * mm, 32 * mm])
    sum_tbl.setStyle(TableStyle([
        ('LINEABOVE', (0, -2), (-1, -2), 1.1, CHARCOAL),
        ('BACKGROUND', (0, -2), (-1, -2), CREAM_BG),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))
    wrapper = Table([['', sum_tbl]], colWidths=[90 * mm, 88 * mm])
    wrapper.setStyle(TableStyle([
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(wrapper)
    story.append(Spacer(1, 8 * mm))

    # --- Non-GST Declaration & Footer Note ---
    story.append(HRFlowable(width='100%', thickness=0.6, color=LINE_COLOR, spaceAfter=3 * mm))
    story.append(_p(
        'Non-GST Notice: PeekPage is not currently registered under GST. This document is an invoice / bill of supply '
        'issued without GST charges and is not a GST Tax Invoice. All amounts are captured from historical order snapshots.',
        s_note,
    ))
    story.append(Spacer(1, 2 * mm))
    story.append(_p(
        f"Thank you for collecting Bengali art with PeekPage. Questions? Reach us at {seller.get('support_email') or 'peekpagewebsite@gmail.com'}.",
        ParagraphStyle('Thanks', parent=s_note, fontName='Helvetica-Bold', textColor=CHARCOAL),
    ))

    def _draw_footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont('Helvetica', 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(16 * mm, 9 * mm, f"PeekPage • Order {order_number} • Non-GST Invoice")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {doc_obj.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    return buffer.getvalue()
