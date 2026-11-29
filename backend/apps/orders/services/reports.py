"""
Reports & Analytics Service
---------------------------
Generates 9 accurate backend reports:
1. sales      - Daily/period sales & order summary
2. products   - Per-product units sold, merchandise value & profit estimates
3. orders     - Detailed order ledger
4. payments   - Payment transactions & method reconciliation
5. refunds    - Refund requests, approvals & amounts
6. inventory  - Current stock valuation, alerts & period movements
7. revenue    - Actual verified net revenue vs uncollected order value
8. discounts  - Coupon redemptions & discount impact
9. profit     - Estimated gross profit & COGS coverage analysis

Clearly distinguishes actual verified revenue from cost/profit estimates.
"""

from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.db.models import Count, F, Q, Sum, DecimalField, ExpressionWrapper
from django.db.models.functions import TruncDay, TruncMonth
from django.utils import timezone

from apps.orders.models import Order, OrderItem
from apps.payments.models import PaymentTransaction, RefundRequest, PaymentMethod
from apps.products.models import Poster
from apps.inventory.models import StockMovement
from apps.promotions.models import Coupon, CouponUsage
from .dashboard import _apply_dates, _money, ZERO_AMOUNT


REPORT_TYPES = {
    'sales': 'Sales Report',
    'products': 'Product Performance Report',
    'orders': 'Order Ledger Report',
    'payments': 'Payment Transactions Report',
    'refunds': 'Refunds & Returns Report',
    'inventory': 'Inventory Valuation & Stock Report',
    'revenue': 'Actual Revenue Reconciliation Report',
    'discounts': 'Coupons & Discounts Report',
    'profit': 'Profit Estimates Report',
}

MONEY_FIELD = DecimalField(max_digits=20, decimal_places=2)


def _date_label(start_date, end_date):
    if start_date and end_date:
        return f"Period: {start_date.isoformat()} to {end_date.isoformat()} (Asia/Kolkata)"
    return "Period: All Time (Asia/Kolkata)"


def _pct(part, whole):
    if not whole or whole <= ZERO_AMOUNT:
        return '0.0%'
    val = ((part / whole) * Decimal('100')).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
    return f"{val}%"


def build_report(*, report_type, start_date=None, end_date=None):
    report_type = (report_type or 'sales').lower()
    if report_type not in REPORT_TYPES:
        raise ValueError(f"Unsupported report type: {report_type}")

    subtitle = f"{_date_label(start_date, end_date)} · Currency: INR"
    handlers = {
        'sales': _build_sales_report,
        'products': _build_products_report,
        'orders': _build_orders_report,
        'payments': _build_payments_report,
        'refunds': _build_refunds_report,
        'inventory': _build_inventory_report,
        'revenue': _build_revenue_report,
        'discounts': _build_discounts_report,
        'profit': _build_profit_report,
    }
    payload = handlers[report_type](start_date=start_date, end_date=end_date)
    payload.setdefault('report_type', report_type)
    payload.setdefault('title', REPORT_TYPES[report_type])
    payload.setdefault('subtitle', subtitle)
    payload.setdefault('disclaimer', '')
    payload.setdefault('is_estimate', False)
    payload['metadata'] = {
        'currency': 'INR',
        'timezone': settings.TIME_ZONE,
        'start_date': start_date.isoformat() if start_date else None,
        'end_date': end_date.isoformat() if end_date else None,
        'generated_at': timezone.now().isoformat(),
        'total_rows': len(payload.get('rows', [])),
    }
    return payload


def _build_sales_report(*, start_date, end_date):
    orders_qs = _apply_dates(Order.objects.all(), 'created_at', start_date, end_date)
    payments_qs = _apply_dates(PaymentTransaction.objects.all(), 'created_at', start_date, end_date)
    refunds_qs = _apply_dates(RefundRequest.objects.filter(status='COMPLETED'), 'requested_at', start_date, end_date)

    summary_agg = orders_qs.aggregate(
        total_orders=Count('pk'),
        non_cancelled_orders=Count('pk', filter=~Q(status='CANCELLED')),
        gross_order_value=Sum('total_amount', filter=~Q(status='CANCELLED')),
        total_discounts=Sum('discount_amount', filter=~Q(status='CANCELLED')),
        shipping_collected=Sum('shipping_charge', filter=~Q(status='CANCELLED')),
    )
    units_sold = (
        _apply_dates(OrderItem.objects.exclude(order__status='CANCELLED'), 'order__created_at', start_date, end_date)
        .aggregate(units=Sum('quantity'))['units']
        or 0
    )

    has_tx = payments_qs.exists()
    if has_tx:
        paid_amt = payments_qs.filter(status__in=['SUCCESS', 'PARTIALLY_REFUNDED', 'REFUNDED']).aggregate(t=Sum('amount'))['t'] or ZERO_AMOUNT
        ref_amt = payments_qs.filter(status__in=['PARTIALLY_REFUNDED', 'REFUNDED']).aggregate(t=Sum('refunded_amount'))['t'] or ZERO_AMOUNT
        actual_net_rev = max(ZERO_AMOUNT, paid_amt - ref_amt)
    else:
        paid_amt = orders_qs.filter(payment_status='PAID').aggregate(t=Sum('total_amount'))['t'] or ZERO_AMOUNT
        ref_amt = refunds_qs.aggregate(t=Sum('amount'))['t'] or ZERO_AMOUNT
        actual_net_rev = max(ZERO_AMOUNT, paid_amt - ref_amt)

    use_monthly = start_date is None or (end_date - start_date).days > 90
    trunc = TruncMonth if use_monthly else TruncDay

    period_rows = (
        orders_qs.annotate(period=trunc('created_at', tzinfo=timezone.get_current_timezone()))
        .values('period')
        .annotate(
            orders_count=Count('pk'),
            non_cancelled_orders=Count('pk', filter=~Q(status='CANCELLED')),
            gross_order_value=Sum('total_amount', filter=~Q(status='CANCELLED')),
            discounts=Sum('discount_amount', filter=~Q(status='CANCELLED')),
            shipping=Sum('shipping_charge', filter=~Q(status='CANCELLED')),
            paid_revenue=Sum('total_amount', filter=Q(payment_status='PAID')),
        )
        .order_by('-period')
    )

    rows = []
    for r in period_rows:
        p_str = r['period'].strftime('%Y-%m') if use_monthly else r['period'].date().isoformat()
        rows.append({
            'period': p_str,
            'orders_count': r['orders_count'] or 0,
            'non_cancelled_orders': r['non_cancelled_orders'] or 0,
            'gross_order_value': _money(r['gross_order_value']),
            'discounts': _money(r['discounts']),
            'shipping': _money(r['shipping']),
            'paid_revenue': _money(r['paid_revenue']),
        })

    return {
        'disclaimer': 'Gross Order Value reflects non-cancelled order totals; Actual Net Revenue reflects verified paid transactions minus completed refunds.',
        'summary_cards': [
            {'label': 'Total Orders', 'value': str(summary_agg['total_orders'] or 0), 'note': f"{summary_agg['non_cancelled_orders'] or 0} non-cancelled", 'tone': 'default'},
            {'label': 'Units Sold', 'value': str(units_sold), 'note': 'Non-cancelled line items', 'tone': 'default'},
            {'label': 'Gross Order Value', 'value': f"₹{_money(summary_agg['gross_order_value'])}", 'note': 'Accrual (excl. cancelled)', 'tone': 'default'},
            {'label': 'Actual Net Revenue', 'value': f"₹{_money(actual_net_rev)}", 'note': 'Verified paid minus refunds', 'tone': 'actual'},
            {'label': 'Total Discounts', 'value': f"₹{_money(summary_agg['total_discounts'])}", 'note': 'Coupons & promo deductions', 'tone': 'default'},
        ],
        'columns': [
            {'key': 'period', 'label': 'Period', 'align': 'left'},
            {'key': 'orders_count', 'label': 'Total Orders', 'align': 'right'},
            {'key': 'non_cancelled_orders', 'label': 'Active Orders', 'align': 'right'},
            {'key': 'gross_order_value', 'label': 'Gross Order Value (₹)', 'align': 'right'},
            {'key': 'discounts', 'label': 'Discounts (₹)', 'align': 'right'},
            {'key': 'shipping', 'label': 'Shipping (₹)', 'align': 'right'},
            {'key': 'paid_revenue', 'label': 'Verified Paid (₹)', 'align': 'right'},
        ],
        'rows': rows,
    }


def _build_products_report(*, start_date, end_date):
    items_qs = _apply_dates(
        OrderItem.objects.exclude(order__status='CANCELLED'),
        'order__created_at',
        start_date,
        end_date,
    )
    merch_expr = ExpressionWrapper(F('price') * F('quantity'), output_field=MONEY_FIELD)
    agg_rows = (
        items_qs.values('poster_id', 'poster__sku', 'poster__title', 'poster__category', 'poster__stock', 'poster__cost_price')
        .annotate(
            units_sold=Sum('quantity'),
            orders_count=Count('order_id', distinct=True),
            merchandise_value=Sum(merch_expr),
        )
        .order_by('-units_sold', 'poster__title')
    )

    total_units = 0
    total_merch = ZERO_AMOUNT
    total_est_profit = ZERO_AMOUNT
    rows = []

    for r in agg_rows:
        units = r['units_sold'] or 0
        merch = r['merchandise_value'] or ZERO_AMOUNT
        unit_cost = r['poster__cost_price']
        est_cogs = (unit_cost * units) if unit_cost is not None else ZERO_AMOUNT
        est_profit = (merch - est_cogs) if unit_cost is not None else None

        total_units += units
        total_merch += merch
        if est_profit is not None:
            total_est_profit += est_profit

        rows.append({
            'sku': r['poster__sku'] or f"PST-{r['poster_id']}",
            'title': r['poster__title'] or 'Deleted Poster',
            'category': r['poster__category'] or '-',
            'current_stock': r['poster__stock'] if r['poster__stock'] is not None else 0,
            'units_sold': units,
            'orders_count': r['orders_count'] or 0,
            'merchandise_value': _money(merch),
            'unit_cost': _money(unit_cost) if unit_cost is not None else 'N/A',
            'estimated_profit': _money(est_profit) if est_profit is not None else 'N/A',
        })

    return {
        'is_estimate': True,
        'disclaimer': 'Estimated profit is calculated from recorded product cost_price where available; products without cost_price show N/A.',
        'summary_cards': [
            {'label': 'Products Sold', 'value': str(len(rows)), 'note': 'Distinct posters ordered', 'tone': 'default'},
            {'label': 'Total Units Sold', 'value': str(total_units), 'note': 'Non-cancelled orders', 'tone': 'default'},
            {'label': 'Merchandise Value', 'value': f"₹{_money(total_merch)}", 'note': 'Historical item prices', 'tone': 'actual'},
            {'label': 'Est. Product Profit', 'value': f"₹{_money(total_est_profit)}", 'note': 'Estimate (costed items only)', 'tone': 'estimate'},
        ],
        'columns': [
            {'key': 'sku', 'label': 'SKU', 'align': 'left'},
            {'key': 'title', 'label': 'Poster Title', 'align': 'left'},
            {'key': 'category', 'label': 'Category', 'align': 'left'},
            {'key': 'current_stock', 'label': 'Stock', 'align': 'right'},
            {'key': 'units_sold', 'label': 'Units Sold', 'align': 'right'},
            {'key': 'orders_count', 'label': 'Orders', 'align': 'right'},
            {'key': 'merchandise_value', 'label': 'Sales Value (₹)', 'align': 'right'},
            {'key': 'unit_cost', 'label': 'Unit Cost (₹)', 'align': 'right'},
            {'key': 'estimated_profit', 'label': 'Est. Profit (₹)', 'align': 'right'},
        ],
        'rows': rows,
    }


def _build_orders_report(*, start_date, end_date):
    orders_qs = (
        _apply_dates(Order.objects.all(), 'created_at', start_date, end_date)
        .annotate(items_count=Sum('items__quantity'))
        .order_by('-created_at', '-pk')
    )
    agg = orders_qs.aggregate(
        total=Count('pk'),
        delivered=Count('pk', filter=Q(status='DELIVERED')),
        cancelled=Count('pk', filter=Q(status='CANCELLED')),
        total_val=Sum('total_amount', filter=~Q(status='CANCELLED')),
    )

    rows = []
    for o in orders_qs[:500]:
        rows.append({
            'id': f"#{o.id}",
            'created_at': timezone.localtime(o.created_at).strftime('%Y-%m-%d %H:%M'),
            'customer_name': o.full_name,
            'city': o.city,
            'items_count': o.items_count or 0,
            'discount_amount': _money(o.discount_amount),
            'shipping_charge': _money(o.shipping_charge),
            'total_amount': _money(o.total_amount),
            'status': o.status,
            'payment_status': o.payment_status,
            'payment_method': o.payment_method or 'COD',
            'courier_name': o.courier_name or '-',
        })

    return {
        'summary_cards': [
            {'label': 'Total Orders', 'value': str(agg['total'] or 0), 'note': 'All statuses in range', 'tone': 'default'},
            {'label': 'Delivered', 'value': str(agg['delivered'] or 0), 'note': 'Completed deliveries', 'tone': 'actual'},
            {'label': 'Cancelled', 'value': str(agg['cancelled'] or 0), 'note': 'Cancelled orders', 'tone': 'warning'},
            {'label': 'Active Order Value', 'value': f"₹{_money(agg['total_val'])}", 'note': 'Excludes cancelled orders', 'tone': 'default'},
        ],
        'columns': [
            {'key': 'id', 'label': 'Order ID', 'align': 'left'},
            {'key': 'created_at', 'label': 'Date', 'align': 'left'},
            {'key': 'customer_name', 'label': 'Customer', 'align': 'left'},
            {'key': 'city', 'label': 'City', 'align': 'left'},
            {'key': 'items_count', 'label': 'Items', 'align': 'right'},
            {'key': 'discount_amount', 'label': 'Discount (₹)', 'align': 'right'},
            {'key': 'total_amount', 'label': 'Total (₹)', 'align': 'right'},
            {'key': 'status', 'label': 'Order Status', 'align': 'left'},
            {'key': 'payment_status', 'label': 'Payment', 'align': 'left'},
            {'key': 'payment_method', 'label': 'Method', 'align': 'left'},
        ],
        'rows': rows,
    }


def _build_payments_report(*, start_date, end_date):
    tx_qs = _apply_dates(PaymentTransaction.objects.select_related('order').all(), 'created_at', start_date, end_date).order_by('-created_at')
    agg = tx_qs.aggregate(
        total_tx=Count('pk'),
        success_tx=Count('pk', filter=Q(status='SUCCESS')),
        failed_tx=Count('pk', filter=Q(status='FAILED')),
        collected=Sum('amount', filter=Q(status__in=['SUCCESS', 'PARTIALLY_REFUNDED', 'REFUNDED'])),
        refunded=Sum('refunded_amount', filter=Q(status__in=['PARTIALLY_REFUNDED', 'REFUNDED'])),
    )
    collected = agg['collected'] or ZERO_AMOUNT
    refunded = agg['refunded'] or ZERO_AMOUNT
    net_collected = max(ZERO_AMOUNT, collected - refunded)

    method_labels = dict(PaymentMethod.choices)
    rows = []
    for tx in tx_qs[:500]:
        net = max(ZERO_AMOUNT, tx.amount - tx.refunded_amount) if tx.status in ['SUCCESS', 'PARTIALLY_REFUNDED', 'REFUNDED'] else ZERO_AMOUNT
        rows.append({
            'transaction_id': tx.transaction_id,
            'order_id': f"#{tx.order_id}",
            'payment_method': method_labels.get(tx.payment_method, tx.payment_method),
            'status': tx.status,
            'amount': _money(tx.amount),
            'refunded_amount': _money(tx.refunded_amount),
            'net_amount': _money(net),
            'created_at': timezone.localtime(tx.created_at).strftime('%Y-%m-%d %H:%M'),
        })

    return {
        'disclaimer': 'Figures reflect verified PaymentTransaction records.',
        'summary_cards': [
            {'label': 'Transactions', 'value': str(agg['total_tx'] or 0), 'note': f"{agg['success_tx'] or 0} successful · {agg['failed_tx'] or 0} failed", 'tone': 'default'},
            {'label': 'Gross Collected', 'value': f"₹{_money(collected)}", 'note': 'Successful payments', 'tone': 'actual'},
            {'label': 'Refunded', 'value': f"₹{_money(refunded)}", 'note': 'Deducted from transactions', 'tone': 'warning'},
            {'label': 'Net Collected', 'value': f"₹{_money(net_collected)}", 'note': 'Actual verified collections', 'tone': 'actual'},
        ],
        'columns': [
            {'key': 'transaction_id', 'label': 'Transaction ID', 'align': 'left'},
            {'key': 'order_id', 'label': 'Order', 'align': 'left'},
            {'key': 'payment_method', 'label': 'Method', 'align': 'left'},
            {'key': 'status', 'label': 'Status', 'align': 'left'},
            {'key': 'amount', 'label': 'Amount (₹)', 'align': 'right'},
            {'key': 'refunded_amount', 'label': 'Refunded (₹)', 'align': 'right'},
            {'key': 'net_amount', 'label': 'Net (₹)', 'align': 'right'},
            {'key': 'created_at', 'label': 'Date', 'align': 'left'},
        ],
        'rows': rows,
    }


def _build_refunds_report(*, start_date, end_date):
    ref_qs = _apply_dates(
        RefundRequest.objects.select_related('payment', 'payment__order').all(),
        'requested_at',
        start_date,
        end_date,
    ).order_by('-requested_at')

    agg = ref_qs.aggregate(
        total_req=Count('pk'),
        completed_count=Count('pk', filter=Q(status='COMPLETED')),
        pending_count=Count('pk', filter=Q(status='PENDING')),
        rejected_count=Count('pk', filter=Q(status='REJECTED')),
        completed_amt=Sum('amount', filter=Q(status='COMPLETED')),
        pending_amt=Sum('amount', filter=Q(status='PENDING')),
    )

    rows = []
    for r in ref_qs[:500]:
        rows.append({
            'id': f"RF-{r.id}",
            'order_id': f"#{r.payment.order_id}" if r.payment_id else '-',
            'customer_name': r.payment.order.full_name if (r.payment_id and r.payment.order_id) else '-',
            'amount': _money(r.amount),
            'status': r.status,
            'reason': r.reason[:60],
            'approved_by': r.approved_by or '-',
            'requested_at': timezone.localtime(r.requested_at).strftime('%Y-%m-%d %H:%M'),
        })

    return {
        'summary_cards': [
            {'label': 'Refund Requests', 'value': str(agg['total_req'] or 0), 'note': f"{agg['rejected_count'] or 0} rejected", 'tone': 'default'},
            {'label': 'Completed Refunds', 'value': f"₹{_money(agg['completed_amt'])}", 'note': f"{agg['completed_count'] or 0} completed", 'tone': 'warning'},
            {'label': 'Pending Refunds', 'value': f"₹{_money(agg['pending_amt'])}", 'note': f"{agg['pending_count'] or 0} awaiting review", 'tone': 'default'},
        ],
        'columns': [
            {'key': 'id', 'label': 'Refund ID', 'align': 'left'},
            {'key': 'order_id', 'label': 'Order', 'align': 'left'},
            {'key': 'customer_name', 'label': 'Customer', 'align': 'left'},
            {'key': 'amount', 'label': 'Amount (₹)', 'align': 'right'},
            {'key': 'status', 'label': 'Status', 'align': 'left'},
            {'key': 'reason', 'label': 'Reason', 'align': 'left'},
            {'key': 'approved_by', 'label': 'Approved By', 'align': 'left'},
            {'key': 'requested_at', 'label': 'Requested At', 'align': 'left'},
        ],
        'rows': rows,
    }


def _build_inventory_report(*, start_date, end_date):
    posters = Poster.objects.filter(is_archived=False).order_by('stock', 'title')
    mov_qs = _apply_dates(StockMovement.objects.all(), 'created_at', start_date, end_date)
    mov_agg = mov_qs.aggregate(
        stock_in=Sum('quantity_change', filter=Q(movement_type='STOCK_IN')),
        stock_out=Sum('quantity_change', filter=Q(movement_type='STOCK_OUT')),
        damaged=Sum('quantity_change', filter=Q(movement_type='DAMAGED')),
        returned=Sum('quantity_change', filter=Q(movement_type='RETURNED')),
    )

    total_stock_units = 0
    low_stock_count = 0
    out_of_stock_count = 0
    est_cost_value = ZERO_AMOUNT
    est_retail_value = ZERO_AMOUNT

    rows = []
    for p in posters:
        threshold = p.low_stock_threshold or settings.LOW_STOCK_THRESHOLD
        if p.stock <= 0:
            st = 'OUT_OF_STOCK'
            out_of_stock_count += 1
        elif p.stock <= threshold:
            st = 'LOW_STOCK'
            low_stock_count += 1
        else:
            st = 'IN_STOCK'

        total_stock_units += p.stock
        retail_val = (p.base_price or ZERO_AMOUNT) * p.stock
        est_retail_value += retail_val
        cost_val = (p.cost_price * p.stock) if p.cost_price is not None else ZERO_AMOUNT
        est_cost_value += cost_val

        rows.append({
            'sku': p.sku or f"PST-{p.id}",
            'title': p.title,
            'category': p.category,
            'stock': p.stock,
            'low_stock_threshold': threshold,
            'stock_status': st,
            'unit_cost': _money(p.cost_price) if p.cost_price is not None else 'N/A',
            'unit_price': _money(p.base_price),
            'est_cost_value': _money(cost_val) if p.cost_price is not None else 'N/A',
            'est_retail_value': _money(retail_val),
        })

    return {
        'is_estimate': True,
        'disclaimer': 'Inventory snapshot reflects current catalogue stock; cost & retail valuations are estimates based on current unit prices.',
        'summary_cards': [
            {'label': 'Total Stock Units', 'value': str(total_stock_units), 'note': f"{len(rows)} active posters", 'tone': 'default'},
            {'label': 'Low / Out of Stock', 'value': f"{low_stock_count} / {out_of_stock_count}", 'note': 'Requires restock attention', 'tone': 'warning'},
            {'label': 'Est. Inventory Cost', 'value': f"₹{_money(est_cost_value)}", 'note': 'Estimate (costed posters)', 'tone': 'estimate'},
            {'label': 'Est. Retail Value', 'value': f"₹{_money(est_retail_value)}", 'note': f"Period Stock In: +{mov_agg['stock_in'] or 0}", 'tone': 'estimate'},
        ],
        'columns': [
            {'key': 'sku', 'label': 'SKU', 'align': 'left'},
            {'key': 'title', 'label': 'Poster Title', 'align': 'left'},
            {'key': 'category', 'label': 'Category', 'align': 'left'},
            {'key': 'stock', 'label': 'Stock', 'align': 'right'},
            {'key': 'stock_status', 'label': 'Status', 'align': 'left'},
            {'key': 'unit_cost', 'label': 'Unit Cost (₹)', 'align': 'right'},
            {'key': 'unit_price', 'label': 'Price (₹)', 'align': 'right'},
            {'key': 'est_retail_value', 'label': 'Est. Retail (₹)', 'align': 'right'},
        ],
        'rows': rows,
    }


def _build_revenue_report(*, start_date, end_date):
    orders_qs = _apply_dates(Order.objects.exclude(status='CANCELLED'), 'created_at', start_date, end_date)
    payments_qs = _apply_dates(PaymentTransaction.objects.all(), 'created_at', start_date, end_date)
    refunds_qs = _apply_dates(RefundRequest.objects.filter(status='COMPLETED'), 'requested_at', start_date, end_date)

    gross_order_value = orders_qs.aggregate(t=Sum('total_amount'))['t'] or ZERO_AMOUNT
    pending_collection = orders_qs.filter(payment_status='PENDING').aggregate(t=Sum('total_amount'))['t'] or ZERO_AMOUNT

    has_tx = payments_qs.exists()
    if has_tx:
        actual_collected = payments_qs.filter(status__in=['SUCCESS', 'PARTIALLY_REFUNDED', 'REFUNDED']).aggregate(t=Sum('amount'))['t'] or ZERO_AMOUNT
        completed_refunds = payments_qs.filter(status__in=['PARTIALLY_REFUNDED', 'REFUNDED']).aggregate(t=Sum('refunded_amount'))['t'] or ZERO_AMOUNT
    else:
        actual_collected = orders_qs.filter(payment_status='PAID').aggregate(t=Sum('total_amount'))['t'] or ZERO_AMOUNT
        completed_refunds = refunds_qs.aggregate(t=Sum('amount'))['t'] or ZERO_AMOUNT

    actual_net_revenue = max(ZERO_AMOUNT, actual_collected - completed_refunds)

    use_monthly = start_date is None or (end_date - start_date).days > 90
    trunc = TruncMonth if use_monthly else TruncDay

    period_orders = (
        orders_qs.annotate(period=trunc('created_at', tzinfo=timezone.get_current_timezone()))
        .values('period')
        .annotate(
            gross_order_value=Sum('total_amount'),
            paid_order_val=Sum('total_amount', filter=Q(payment_status='PAID')),
            pending_val=Sum('total_amount', filter=Q(payment_status='PENDING')),
        )
        .order_by('-period')
    )

    rows = []
    for r in period_orders:
        p_str = r['period'].strftime('%Y-%m') if use_monthly else r['period'].date().isoformat()
        collected_p = r['paid_order_val'] or ZERO_AMOUNT
        rows.append({
            'period': p_str,
            'gross_order_value': _money(r['gross_order_value']),
            'actual_collected': _money(collected_p),
            'pending_collection': _money(r['pending_val']),
        })

    return {
        'disclaimer': 'Actual Net Revenue counts only verified collected payments minus completed refunds. Gross Order Value includes unpaid/COD pending orders.',
        'summary_cards': [
            {'label': 'Actual Collected', 'value': f"₹{_money(actual_collected)}", 'note': 'Verified paid amounts', 'tone': 'actual'},
            {'label': 'Completed Refunds', 'value': f"₹{_money(completed_refunds)}", 'note': 'Returned to customers', 'tone': 'warning'},
            {'label': 'Actual Net Revenue', 'value': f"₹{_money(actual_net_revenue)}", 'note': 'Actual collected minus refunds', 'tone': 'actual'},
            {'label': 'Pending Collection', 'value': f"₹{_money(pending_collection)}", 'note': 'Unpaid / COD awaiting settlement', 'tone': 'default'},
        ],
        'columns': [
            {'key': 'period', 'label': 'Period', 'align': 'left'},
            {'key': 'gross_order_value', 'label': 'Gross Order Value (₹)', 'align': 'right'},
            {'key': 'actual_collected', 'label': 'Verified Collected (₹)', 'align': 'right'},
            {'key': 'pending_collection', 'label': 'Pending Collection (₹)', 'align': 'right'},
        ],
        'rows': rows,
    }


def _build_discounts_report(*, start_date, end_date):
    coupons = Coupon.objects.all().order_by('-created_at')
    usages_qs = _apply_dates(CouponUsage.objects.select_related('order', 'coupon').all(), 'used_at', start_date, end_date)

    usage_map = {}
    total_redemptions = 0
    total_discount_given = ZERO_AMOUNT
    total_order_rev = ZERO_AMOUNT

    for u in usages_qs:
        cid = u.coupon_id
        if cid not in usage_map:
            usage_map[cid] = {'count': 0, 'discount': ZERO_AMOUNT, 'revenue': ZERO_AMOUNT}
        usage_map[cid]['count'] += 1
        disc = u.order.discount_amount if u.order_id else ZERO_AMOUNT
        rev = u.order.total_amount if u.order_id else ZERO_AMOUNT
        usage_map[cid]['discount'] += disc
        usage_map[cid]['revenue'] += rev

        total_redemptions += 1
        total_discount_given += disc
        total_order_rev += rev

    rows = []
    active_count = 0
    for c in coupons:
        if c.is_active:
            active_count += 1
        stats = usage_map.get(c.id, {'count': 0, 'discount': ZERO_AMOUNT, 'revenue': ZERO_AMOUNT})
        rows.append({
            'code': c.code,
            'discount_type': c.get_discount_type_display(),
            'discount_value': f"{c.discount_value}%" if c.discount_type == 'PERCENTAGE' else f"₹{_money(c.discount_value)}",
            'status': 'Active' if c.is_active else 'Inactive',
            'redemptions': stats['count'],
            'total_discount_given': _money(stats['discount']),
            'order_revenue_generated': _money(stats['revenue']),
        })

    return {
        'summary_cards': [
            {'label': 'Total Coupons', 'value': str(len(rows)), 'note': f"{active_count} active", 'tone': 'default'},
            {'label': 'Redemptions', 'value': str(total_redemptions), 'note': 'In selected period', 'tone': 'default'},
            {'label': 'Total Discount Given', 'value': f"₹{_money(total_discount_given)}", 'note': 'Customer savings', 'tone': 'warning'},
            {'label': 'Coupon Order Revenue', 'value': f"₹{_money(total_order_rev)}", 'note': 'Orders using coupons', 'tone': 'actual'},
        ],
        'columns': [
            {'key': 'code', 'label': 'Coupon Code', 'align': 'left'},
            {'key': 'discount_type', 'label': 'Type', 'align': 'left'},
            {'key': 'discount_value', 'label': 'Value', 'align': 'right'},
            {'key': 'status', 'label': 'Status', 'align': 'left'},
            {'key': 'redemptions', 'label': 'Redemptions', 'align': 'right'},
            {'key': 'total_discount_given', 'label': 'Discount Given (₹)', 'align': 'right'},
            {'key': 'order_revenue_generated', 'label': 'Order Revenue (₹)', 'align': 'right'},
        ],
        'rows': rows,
    }


def _build_profit_report(*, start_date, end_date):
    items_qs = _apply_dates(
        OrderItem.objects.exclude(order__status='CANCELLED'),
        'order__created_at',
        start_date,
        end_date,
    )
    merch_expr = ExpressionWrapper(F('price') * F('quantity'), output_field=MONEY_FIELD)
    agg_rows = (
        items_qs.values('poster_id', 'poster__sku', 'poster__title', 'poster__cost_price')
        .annotate(
            units_sold=Sum('quantity'),
            merchandise_value=Sum(merch_expr),
        )
        .order_by('-merchandise_value', 'poster__title')
    )

    orders_qs = _apply_dates(Order.objects.exclude(status='CANCELLED'), 'created_at', start_date, end_date)
    payments_qs = _apply_dates(PaymentTransaction.objects.all(), 'created_at', start_date, end_date)
    refunds_qs = _apply_dates(RefundRequest.objects.filter(status='COMPLETED'), 'requested_at', start_date, end_date)

    if payments_qs.exists():
        paid_amt = payments_qs.filter(status__in=['SUCCESS', 'PARTIALLY_REFUNDED', 'REFUNDED']).aggregate(t=Sum('amount'))['t'] or ZERO_AMOUNT
        ref_amt = payments_qs.filter(status__in=['PARTIALLY_REFUNDED', 'REFUNDED']).aggregate(t=Sum('refunded_amount'))['t'] or ZERO_AMOUNT
        actual_net_rev = max(ZERO_AMOUNT, paid_amt - ref_amt)
    else:
        paid_amt = orders_qs.filter(payment_status='PAID').aggregate(t=Sum('total_amount'))['t'] or ZERO_AMOUNT
        ref_amt = refunds_qs.aggregate(t=Sum('amount'))['t'] or ZERO_AMOUNT
        actual_net_rev = max(ZERO_AMOUNT, paid_amt - ref_amt)

    total_merch = ZERO_AMOUNT
    total_est_cogs = ZERO_AMOUNT
    costed_units = 0
    total_units = 0

    rows = []
    for r in agg_rows:
        units = r['units_sold'] or 0
        merch = r['merchandise_value'] or ZERO_AMOUNT
        unit_cost = r['poster__cost_price']
        total_units += units
        total_merch += merch

        if unit_cost is not None:
            est_cogs = unit_cost * units
            est_profit = merch - est_cogs
            total_est_cogs += est_cogs
            costed_units += units
            margin_str = _pct(est_profit, merch)
        else:
            est_cogs = None
            est_profit = None
            margin_str = 'N/A'

        rows.append({
            'sku': r['poster__sku'] or f"PST-{r['poster_id']}",
            'title': r['poster__title'] or 'Deleted Poster',
            'units_sold': units,
            'merchandise_value': _money(merch),
            'unit_cost': _money(unit_cost) if unit_cost is not None else 'Missing',
            'estimated_cogs': _money(est_cogs) if est_cogs is not None else 'N/A',
            'estimated_profit': _money(est_profit) if est_profit is not None else 'N/A',
            'estimated_margin': margin_str,
        })

    estimated_gross_profit = actual_net_rev - total_est_cogs
    coverage_pct = _pct(Decimal(costed_units), Decimal(total_units)) if total_units else '0.0%'

    return {
        'is_estimate': True,
        'disclaimer': (
            f'PROFIT ESTIMATE ONLY (Not audited accounting profit). Calculated as Actual Net Revenue minus recorded product COGS '
            f'(cost price recorded for {coverage_pct} of sold units). Excludes gateway fees, packaging, and overhead.'
        ),
        'summary_cards': [
            {'label': 'Actual Net Revenue', 'value': f"₹{_money(actual_net_rev)}", 'note': 'Verified paid minus refunds', 'tone': 'actual'},
            {'label': 'Est. Product COGS', 'value': f"₹{_money(total_est_cogs)}", 'note': f'Cost price coverage: {coverage_pct}', 'tone': 'estimate'},
            {'label': 'Est. Gross Profit', 'value': f"₹{_money(estimated_gross_profit)}", 'note': 'Actual net revenue - Est. COGS', 'tone': 'estimate'},
            {'label': 'Est. Gross Margin', 'value': _pct(estimated_gross_profit, actual_net_rev), 'note': 'Estimate before overheads', 'tone': 'estimate'},
        ],
        'columns': [
            {'key': 'sku', 'label': 'SKU', 'align': 'left'},
            {'key': 'title', 'label': 'Poster Title', 'align': 'left'},
            {'key': 'units_sold', 'label': 'Units', 'align': 'right'},
            {'key': 'merchandise_value', 'label': 'Sales (₹)', 'align': 'right'},
            {'key': 'unit_cost', 'label': 'Unit Cost (₹)', 'align': 'right'},
            {'key': 'estimated_cogs', 'label': 'Est. COGS (₹)', 'align': 'right'},
            {'key': 'estimated_profit', 'label': 'Est. Profit (₹)', 'align': 'right'},
            {'key': 'estimated_margin', 'label': 'Est. Margin', 'align': 'right'},
        ],
        'rows': rows,
    }
