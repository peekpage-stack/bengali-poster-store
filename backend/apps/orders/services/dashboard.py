from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.db.models import (
    CharField,
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    Min,
    OuterRef,
    Q,
    Subquery,
    Sum,
)
from django.db.models.functions import Coalesce, TruncDay, TruncMonth, TruncWeek
from django.utils import timezone

from apps.accounts.models import User
from apps.products.models import Poster
from apps.merchandise.models import MerchandiseProduct
from apps.orders.models import Order, OrderItem
from apps.payments.models import PaymentMethod, PaymentTransaction, RefundRequest

PAID_TX_STATUSES = ['SUCCESS', 'CAPTURED', 'COLLECTED', 'PARTIALLY_REFUNDED', 'REFUNDED']
PAID_ORDER_STATUSES = ['PAID', 'CAPTURED', 'COLLECTED']
PREPAID_PAYMENT_METHODS = ['RAZORPAY', 'UPI', 'DEBIT_CARD', 'CREDIT_CARD', 'NET_BANKING']


STATUS_LABELS = dict(Order.STATUS_CHOICES)
PAYMENT_STATUS_LABELS = dict(Order.PAYMENT_STATUS_CHOICES)
PAYMENT_METHOD_LABELS = dict(PaymentMethod.choices)
MONEY_OUTPUT_FIELD = DecimalField(max_digits=20, decimal_places=2)
ZERO_AMOUNT = Decimal('0.00')


def _date_bounds(start_date, end_date):
    current_timezone = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(start_date, time.min), current_timezone)
    end = timezone.make_aware(
        datetime.combine(end_date + timedelta(days=1), time.min),
        current_timezone,
    )
    return start, end


def _apply_dates(queryset, field, start_date, end_date):
    if start_date is None:
        return queryset
    start, end = _date_bounds(start_date, end_date)
    return queryset.filter(**{
        f'{field}__gte': start,
        f'{field}__lt': end,
    })


def _money(value):
    return f'{(value or ZERO_AMOUNT):.2f}'


def _increment_month(value):
    if value.month == 12:
        return date(value.year + 1, 1, 1)
    return date(value.year, value.month + 1, 1)


def _bucket_start(value, granularity):
    if granularity == 'daily':
        return value
    if granularity == 'weekly':
        return value - timedelta(days=value.weekday())
    return value.replace(day=1)


def _period_labels(start_date, end_date, granularity):
    current = _bucket_start(start_date, granularity)
    last = _bucket_start(end_date, granularity)
    labels = []
    while current <= last:
        labels.append(
            current.strftime('%Y-%m')
            if granularity == 'monthly'
            else current.isoformat()
        )
        if granularity == 'daily':
            current += timedelta(days=1)
        elif granularity == 'weekly':
            current += timedelta(days=7)
        else:
            current = _increment_month(current)
    return labels


def _period_key(value, granularity):
    local_date = timezone.localtime(value).date()
    if granularity == 'monthly':
        return local_date.strftime('%Y-%m')
    return _bucket_start(local_date, granularity).isoformat()


def _trend_queryset(queryset, field, granularity):
    truncator = {
        'daily': TruncDay,
        'weekly': TruncWeek,
        'monthly': TruncMonth,
    }[granularity]
    return queryset.annotate(
        period=truncator(field, tzinfo=timezone.get_current_timezone()),
    )


def _trend_window(start_date, end_date, earliest_order_date):
    today = timezone.localdate()
    if start_date is not None:
        duration = (end_date - start_date).days + 1
        granularity = 'daily' if duration <= 90 else 'weekly' if duration <= 366 else 'monthly'
        return start_date, end_date, granularity

    if earliest_order_date is None:
        return None, None, 'monthly'

    earliest_month = earliest_order_date.replace(day=1)
    current_month = today.replace(day=1)
    oldest_visible_month = current_month
    for _ in range(59):
        oldest_visible_month = (
            date(oldest_visible_month.year - 1, 12, 1)
            if oldest_visible_month.month == 1
            else date(oldest_visible_month.year, oldest_visible_month.month - 1, 1)
        )
    return max(earliest_month, oldest_visible_month), today, 'monthly'


def _image_url(request, image_name):
    if not image_name:
        return None
    try:
        image_path = Poster._meta.get_field('image').storage.url(str(image_name))
    except (ValueError, OSError):
        return None
    return request.build_absolute_uri(image_path) if request else image_path


def build_dashboard_analytics(*, start_date, end_date, request):
    order_queryset = _apply_dates(Order.objects.all(), 'created_at', start_date, end_date)
    grouped_orders = list(
        order_queryset.order_by()
        .values('status')
        .annotate(
            count=Count('pk'),
            total_value=Sum('total_amount'),
            first_created_at=Min('created_at'),
        )
    )

    status_counts = {status: 0 for status in STATUS_LABELS}
    unknown_statuses = {}
    gross_order_value = ZERO_AMOUNT
    cancelled_order_value = ZERO_AMOUNT
    delivered_order_value = ZERO_AMOUNT
    non_cancelled_order_value = ZERO_AMOUNT
    first_order_date = None

    for item in grouped_orders:
        raw_status = item['status'] or ''
        count = item['count']
        value = item['total_value'] or ZERO_AMOUNT
        if raw_status in status_counts:
            status_counts[raw_status] = count
        else:
            unknown_statuses[raw_status or 'UNKNOWN'] = count
        gross_order_value += value
        if raw_status == 'CANCELLED':
            cancelled_order_value += value
        else:
            non_cancelled_order_value += value
        if raw_status == 'DELIVERED':
            delivered_order_value += value
        created_at = item['first_created_at']
        if created_at:
            order_date = timezone.localtime(created_at).date()
            first_order_date = min(first_order_date, order_date) if first_order_date else order_date

    total_orders = sum(status_counts.values()) + sum(unknown_statuses.values())
    non_cancelled_orders = total_orders - status_counts['CANCELLED']
    average_order_value = (
        (non_cancelled_order_value / non_cancelled_orders).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP,
        )
        if non_cancelled_orders
        else ZERO_AMOUNT
    )

    status_distribution = [
        {'status': status, 'label': STATUS_LABELS[status], 'count': status_counts[status]}
        for status, _label in Order.STATUS_CHOICES
    ]
    status_distribution.extend(
        {
            'status': raw_status,
            'label': f'Unrecognized: {raw_status}',
            'count': unknown_statuses[raw_status],
        }
        for raw_status in sorted(unknown_statuses)
    )

    all_customers = User.objects.filter(is_staff=False, is_superuser=False)
    customer_summary = all_customers.aggregate(
        registered_customers=Count('pk'),
        active_customers=Count('pk', filter=Q(is_active=True)),
        first_created_at=Min('created_at'),
    )
    earliest_customer_date = customer_summary['first_created_at']
    if earliest_customer_date:
        earliest_customer_date = timezone.localtime(earliest_customer_date).date()
    period_customer_count = _apply_dates(
        all_customers,
        'created_at',
        start_date,
        end_date,
    ).count()
    earliest_activity_date = min(
        (value for value in (first_order_date, earliest_customer_date) if value),
        default=None,
    )

    trend_start, trend_end, granularity = _trend_window(
        start_date,
        end_date,
        earliest_activity_date,
    )
    trend_range_is_limited = bool(
        start_date is None
        and earliest_activity_date
        and trend_start
        and trend_start > earliest_activity_date.replace(day=1)
    )
    payment_queryset = _apply_dates(PaymentTransaction.objects.all(), 'created_at', start_date, end_date)
    payment_summary = payment_queryset.aggregate(
        tx_count=Count('pk'),
        paid_amount=Sum('amount', filter=Q(status__in=PAID_TX_STATUSES)),
        refunded_amount_tx=Sum('refunded_amount', filter=Q(status__in=['PARTIALLY_REFUNDED', 'REFUNDED'])),
    )
    paid_orders_revenue = (
        order_queryset.filter(payment_status__in=PAID_ORDER_STATUSES).aggregate(total=Sum('total_amount'))['total']
        or ZERO_AMOUNT
    )
    has_payment_tx = (payment_summary['tx_count'] or 0) > 0
    if has_payment_tx:
        verified_revenue = max(
            ZERO_AMOUNT,
            (payment_summary['paid_amount'] or ZERO_AMOUNT) - (payment_summary['refunded_amount_tx'] or ZERO_AMOUNT),
        )
    else:
        verified_revenue = paid_orders_revenue

    # Razorpay gateway breakdown (single aggregate query)
    rzp_tx_summary = payment_queryset.filter(
        Q(payment_gateway='RAZORPAY') | Q(payment_method__in=PREPAID_PAYMENT_METHODS)
    ).aggregate(
        total=Count('pk'),
        captured=Count('pk', filter=Q(status__in=['CAPTURED', 'SUCCESS'])),
        authorized=Count('pk', filter=Q(status='AUTHORIZED')),
        failed=Count('pk', filter=Q(status='FAILED')),
        refunded=Count('pk', filter=Q(status__in=['REFUNDED', 'PARTIALLY_REFUNDED'])),
        captured_amount=Sum('amount', filter=Q(status__in=['CAPTURED', 'SUCCESS', 'PARTIALLY_REFUNDED', 'REFUNDED'])),
    )
    order_method_counts = order_queryset.aggregate(
        prepaid_orders=Count('pk', filter=Q(payment_method__in=PREPAID_PAYMENT_METHODS)),
        cod_orders=Count('pk', filter=Q(payment_method='COD')),
    )

    # Today's & current-month order counts in configured local timezone (Asia/Kolkata)
    local_today = timezone.localdate()
    today_orders_count = _apply_dates(Order.objects.all(), 'created_at', local_today, local_today).count()
    month_start = local_today.replace(day=1)
    monthly_orders_count = _apply_dates(Order.objects.all(), 'created_at', month_start, local_today).count()

    refund_queryset = _apply_dates(RefundRequest.objects.all(), 'requested_at', start_date, end_date)
    refund_summary = refund_queryset.aggregate(
        refunds_count=Count('pk', filter=Q(status='COMPLETED')),
        pending_refunds_count=Count('pk', filter=Q(status='PENDING')),
        total_refunded_amount=Sum('amount', filter=Q(status='COMPLETED')),
    )
    refunds_count = refund_summary['refunds_count'] or 0
    pending_refunds_count = refund_summary['pending_refunds_count'] or 0
    total_refunded_amount = refund_summary['total_refunded_amount'] or ZERO_AMOUNT

    # Payment status & method distribution
    payment_status_rows = list(
        order_queryset.order_by()
        .values('payment_status')
        .annotate(count=Count('pk'), total_value=Sum('total_amount'))
    )
    payment_status_map = {row['payment_status']: row for row in payment_status_rows}
    payment_status_distribution = [
        {
            'status': st,
            'label': PAYMENT_STATUS_LABELS[st],
            'count': payment_status_map.get(st, {}).get('count', 0),
            'amount': _money(payment_status_map.get(st, {}).get('total_value')),
        }
        for st, _lbl in Order.PAYMENT_STATUS_CHOICES
    ]

    payment_method_rows = list(
        order_queryset.order_by()
        .values('payment_method')
        .annotate(count=Count('pk'), total_value=Sum('total_amount'))
    )
    payment_method_distribution = []
    for row in payment_method_rows:
        method = row['payment_method'] or 'COD'
        payment_method_distribution.append({
            'method': method,
            'label': PAYMENT_METHOD_LABELS.get(method, method),
            'count': row['count'],
            'amount': _money(row['total_value']),
        })
    payment_method_distribution.sort(key=lambda x: (-x['count'], x['method']))

    order_trends = []
    order_value_trends = []
    revenue_trends = []
    customer_trends = []

    if trend_start is not None:
        labels = _period_labels(trend_start, trend_end, granularity)
        trend_orders = _apply_dates(
            Order.objects.all(),
            'created_at',
            trend_start,
            trend_end,
        )
        order_rows = (
            _trend_queryset(trend_orders, 'created_at', granularity)
            .values('period')
            .annotate(
                orders=Count('pk'),
                non_cancelled_orders=Count('pk', filter=~Q(status='CANCELLED')),
                cancelled_orders=Count('pk', filter=Q(status='CANCELLED')),
                unknown_status_orders=Count(
                    'pk',
                    filter=~Q(status__in=list(STATUS_LABELS)),
                ),
                gross_order_value=Sum('total_amount'),
                non_cancelled_order_value=Sum(
                    'total_amount',
                    filter=~Q(status='CANCELLED'),
                ),
                cancelled_order_value=Sum(
                    'total_amount',
                    filter=Q(status='CANCELLED'),
                ),
                paid_order_revenue=Sum(
                    'total_amount',
                    filter=Q(payment_status__in=PAID_ORDER_STATUSES),
                ),
            )
            .order_by('period')
        )
        order_by_period = {
            _period_key(item['period'], granularity): item
            for item in order_rows
        }

        revenue_by_period = {}
        if has_payment_tx:
            trend_payments = _apply_dates(
                PaymentTransaction.objects.filter(
                    status__in=PAID_TX_STATUSES
                ),
                'created_at',
                trend_start,
                trend_end,
            )
            payment_rows = (
                _trend_queryset(trend_payments, 'created_at', granularity)
                .values('period')
                .annotate(
                    revenue=Sum(
                        ExpressionWrapper(
                            F('amount') - F('refunded_amount'),
                            output_field=MONEY_OUTPUT_FIELD,
                        )
                    )
                )
                .order_by('period')
            )
            revenue_by_period = {
                _period_key(item['period'], granularity): max(ZERO_AMOUNT, item['revenue'] or ZERO_AMOUNT)
                for item in payment_rows
            }

        for label in labels:
            item = order_by_period.get(label, {})
            order_trends.append({
                'period': label,
                'orders': item.get('orders', 0),
                'non_cancelled_orders': item.get('non_cancelled_orders', 0),
                'cancelled_orders': item.get('cancelled_orders', 0),
                'unknown_status_orders': item.get('unknown_status_orders', 0),
            })
            order_value_trends.append({
                'period': label,
                'gross_order_value': _money(item.get('gross_order_value')),
                'non_cancelled_order_value': _money(item.get('non_cancelled_order_value')),
                'cancelled_order_value': _money(item.get('cancelled_order_value')),
            })
            rev_val = (
                revenue_by_period.get(label, ZERO_AMOUNT)
                if has_payment_tx
                else (item.get('paid_order_revenue') or ZERO_AMOUNT)
            )
            revenue_trends.append({
                'period': label,
                'revenue': _money(rev_val),
            })

        customer_queryset = _apply_dates(
            User.objects.filter(is_staff=False, is_superuser=False),
            'created_at',
            trend_start,
            trend_end,
        )
        customer_rows = (
            _trend_queryset(customer_queryset, 'created_at', granularity)
            .values('period')
            .annotate(customers=Count('pk'))
            .order_by('period')
        )
        customers_by_period = {
            _period_key(item['period'], granularity): item['customers']
            for item in customer_rows
        }
        customer_trends = [
            {'period': label, 'registrations': customers_by_period.get(label, 0)}
            for label in labels
        ]

    purchasing_orders = _apply_dates(
        Order.objects.exclude(status='CANCELLED').filter(
            user__is_staff=False,
            user__is_superuser=False,
        ),
        'created_at',
        start_date,
        end_date,
    )
    customers_with_orders = (
        purchasing_orders.order_by()
        .values('user_id')
        .annotate(order_count=Count('pk'))
    )
    customers_with_orders_count = customers_with_orders.count()
    repeat_customers_count = customers_with_orders.filter(order_count__gte=2).count()

    low_stock_threshold = settings.LOW_STOCK_THRESHOLD
    product_summary = Poster.objects.aggregate(
        total_products=Count('pk'),
        active_products=Count('pk', filter=Q(is_active=True)),
        inactive_products=Count('pk', filter=Q(is_active=False)),
        available_stock=Sum('stock'),
        active_available_stock=Sum('stock', filter=Q(is_active=True)),
        low_stock_products=Count(
            'pk',
            filter=Q(is_active=True, stock__gt=0, stock__lte=low_stock_threshold),
        ),
        out_of_stock_products=Count('pk', filter=Q(is_active=True, stock=0)),
    )

    inventory_alerts = []
    for poster in (
        Poster.objects.filter(is_active=True, stock__lte=low_stock_threshold)
        .order_by('stock', 'pk')[:10]
    ):
        inventory_alerts.append({
            'id': poster.pk,
            'title': poster.title,
            'bengali_title': poster.bengali_title,
            'stock': poster.stock,
            'is_active': poster.is_active,
            'alert_type': 'OUT_OF_STOCK' if poster.stock == 0 else 'LOW_STOCK',
            'image_url': _image_url(request, poster.image.name if poster.image else None),
        })

    category_stats = {
        item['category']: item
        for item in Poster.objects.order_by()
        .values('category')
        .annotate(
            total_products=Count('pk'),
            active_products=Count('pk', filter=Q(is_active=True)),
            current_stock=Sum('stock'),
        )
    }

    merchandise_value = ExpressionWrapper(
        F('price') * F('quantity'),
        output_field=MONEY_OUTPUT_FIELD,
    )
    qualifying_items = OrderItem.objects.exclude(order__status='CANCELLED')
    qualifying_items = _apply_dates(qualifying_items, 'order__created_at', start_date, end_date)

    # Separate Poster items (poster_id NOT NULL) from Merchandise items (poster_id IS NULL)
    # Fixes TypeError: '<' not supported between instances of 'NoneType' and 'str' in category sorting
    poster_items = qualifying_items.filter(poster__isnull=False)
    merch_items = qualifying_items.filter(product_type='MERCHANDISE')

    poster_sales_agg = poster_items.aggregate(
        units=Sum('quantity'),
        value=Sum(merchandise_value),
    )
    merch_sales_agg = merch_items.aggregate(
        units=Sum('quantity'),
        value=Sum(merchandise_value),
        orders=Count('order_id', distinct=True),
    )
    merch_product_summary = MerchandiseProduct.objects.filter(is_archived=False).aggregate(
        total=Count('pk'),
        active=Count('pk', filter=Q(is_active=True)),
    )

    category_sales = {
        item['poster__category']: item
        for item in poster_items.exclude(poster__category__isnull=True)
        .exclude(poster__category='')
        .order_by()
        .values('poster__category')
        .annotate(
            ordered_units=Sum('quantity'),
            distinct_orders=Count('order_id', distinct=True),
            non_cancelled_merchandise_value=Sum(merchandise_value),
        )
        if item.get('poster__category')
    }

    category_labels = dict(Poster.CATEGORY_CHOICES)
    all_categories = sorted(
        str(cat)
        for cat in (set(category_labels) | set(category_stats) | set(category_sales))
        if cat is not None and str(cat).strip() != ''
    )
    category_performance = []
    for category in all_categories:
        products = category_stats.get(category, {})
        sales = category_sales.get(category, {})
        category_performance.append({
            'category': category,
            'category_display': category_labels.get(category, category),
            'total_products': products.get('total_products', 0),
            'active_products': products.get('active_products', 0),
            'current_stock': products.get('current_stock') or 0,
            'ordered_units': sales.get('ordered_units') or 0,
            'distinct_orders': sales.get('distinct_orders') or 0,
            'non_cancelled_merchandise_value': _money(
                sales.get('non_cancelled_merchandise_value'),
            ),
        })

    snapshot_title = (
        OrderItem.objects.filter(
            poster_id=OuterRef('poster_id'),
        )
        .exclude(order__status='CANCELLED')
        .exclude(poster_title='')
    )
    snapshot_title = _apply_dates(
        snapshot_title,
        'order__created_at',
        start_date,
        end_date,
    ).order_by('-order__created_at', '-pk').values('poster_title')[:1]

    bestselling_rows = (
        poster_items.order_by()
        .values(
            'poster_id',
            'poster__title',
            'poster__bengali_title',
            'poster__category',
            'poster__image',
        )
        .annotate(
            title=Coalesce(
                Subquery(snapshot_title, output_field=CharField()),
                F('poster__title'),
                output_field=CharField(),
            ),
            total_ordered_quantity=Sum('quantity'),
            distinct_orders=Count('order_id', distinct=True),
            historical_merchandise_value=Sum(merchandise_value),
        )
        .order_by('-total_ordered_quantity', 'poster_id')[:10]
    )
    best_selling_products = [
        {
            'poster_id': item['poster_id'],
            'title': item['title'] or item['poster__title'],
            'bengali_title': item['poster__bengali_title'],
            'category': item['poster__category'],
            'image_url': _image_url(request, item['poster__image']),
            'total_ordered_quantity': item['total_ordered_quantity'],
            'distinct_orders': item['distinct_orders'],
            'historical_merchandise_value': _money(item['historical_merchandise_value']),
        }
        for item in bestselling_rows
    ]

    recent_orders = []
    for item in (
        order_queryset.order_by('-created_at', '-pk')
        .values(
            'id',
            'user__full_name',
            'full_name',
            'created_at',
            'total_amount',
            'status',
        )
        .annotate(item_count=Sum('items__quantity'))[:5]
    ):
        recent_orders.append({
            'id': item['id'],
            'customer_name': item['user__full_name'] or item['full_name'] or 'Customer',
            'created_at': item['created_at'].isoformat() if item['created_at'] else None,
            'total_amount': _money(item['total_amount']),
            'status': item['status'],
            'status_display': STATUS_LABELS.get(
                item['status'],
                f'Unrecognized: {item["status"] or "UNKNOWN"}',
            ),
            'item_count': item['item_count'] or 0,
        })

    summary = {
        'total_orders': total_orders,
        'non_cancelled_orders': non_cancelled_orders,
        'pending_orders': status_counts['PENDING'],
        'processing_orders': status_counts['PROCESSING'],
        'shipped_orders': status_counts['SHIPPED'],
        'out_for_delivery_orders': status_counts['OUT_FOR_DELIVERY'],
        'delivered_orders': status_counts['DELIVERED'],
        'cancelled_orders': status_counts['CANCELLED'],
        'unknown_status_orders': sum(unknown_statuses.values()),
        'gross_order_value': _money(gross_order_value),
        'non_cancelled_order_value': _money(non_cancelled_order_value),
        'cancelled_order_value': _money(cancelled_order_value),
        'delivered_order_value': _money(delivered_order_value),
        'average_non_cancelled_order_value': _money(average_order_value),
        'verified_revenue': _money(verified_revenue),
        'total_refunded_amount': _money(total_refunded_amount),
        'refunds_count': refunds_count,
        'pending_refunds_count': pending_refunds_count,
        'registered_customers': customer_summary['registered_customers'],
        'active_customers': customer_summary['active_customers'],
        'new_customers': period_customer_count,
        'customers_with_orders': customers_with_orders_count,
        'repeat_customers': repeat_customers_count,
        'total_products': product_summary['total_products'],
        'active_products': product_summary['active_products'],
        'inactive_products': product_summary['inactive_products'],
        'available_stock': product_summary['available_stock'] or 0,
        'active_available_stock': product_summary['active_available_stock'] or 0,
        'low_stock_products': product_summary['low_stock_products'],
        'out_of_stock_products': product_summary['out_of_stock_products'],
        # Extended marketplace, order-period, and payment-method summary metrics
        'today_orders': today_orders_count,
        'monthly_orders': monthly_orders_count,
        'prepaid_orders': order_method_counts['prepaid_orders'] or 0,
        'cod_orders': order_method_counts['cod_orders'] or 0,
        'poster_units_sold': poster_sales_agg['units'] or 0,
        'poster_sales_value': _money(poster_sales_agg['value']),
        'merchandise_units_sold': merch_sales_agg['units'] or 0,
        'merchandise_sales_value': _money(merch_sales_agg['value']),
        'merchandise_orders_count': merch_sales_agg['orders'] or 0,
        'total_merchandise_products': merch_product_summary['total'] or 0,
        'active_merchandise_products': merch_product_summary['active'] or 0,
    }

    razorpay_stats = {
        'total_transactions': rzp_tx_summary['total'] or 0,
        'captured_count': rzp_tx_summary['captured'] or 0,
        'authorized_count': rzp_tx_summary['authorized'] or 0,
        'failed_count': rzp_tx_summary['failed'] or 0,
        'refunded_count': rzp_tx_summary['refunded'] or 0,
        'captured_amount': _money(rzp_tx_summary['captured_amount']),
    }

    return {
        'summary': summary,
        'razorpay_stats': razorpay_stats,
        'order_status_distribution': status_distribution,
        'payment_status_distribution': payment_status_distribution,
        'payment_method_distribution': payment_method_distribution,
        'order_trends': order_trends,
        'order_value_trends': order_value_trends,
        'revenue_trends': revenue_trends,
        'customer_registration_trends': customer_trends,
        'best_selling_products': best_selling_products,
        'category_performance': category_performance,
        'inventory_alerts': inventory_alerts,
        'recent_orders': recent_orders,
        'metadata': {
            'currency': 'INR',
            'timezone': settings.TIME_ZONE,
            'generated_at': timezone.now().isoformat(),
            'start_date': start_date.isoformat() if start_date else None,
            'end_date': end_date.isoformat() if end_date else None,
            'end_date_inclusive': True,
            'order_date_field': 'created_at',
            'customer_date_field': 'created_at',
            'new_customers_scope': 'Customer accounts created in the selected date range',
            'repeat_customers_definition': (
                'Customers with at least two non-cancelled orders created in the selected range'
            ),
            'inventory_scope': 'current_state',
            'best_seller_definition': 'Units in orders not currently CANCELLED',
            'category_attribution': 'Current poster category; historical category snapshots are unavailable',
            'delivered_value_definition': (
                'Current DELIVERED status for orders created in the selected range; not delivery dates'
            ),
            'trend_granularity': granularity,
            'trend_start_date': trend_start.isoformat() if trend_start else None,
            'trend_end_date': trend_end.isoformat() if trend_end else None,
            'trend_range_is_limited': trend_range_is_limited,
            'low_stock_threshold': low_stock_threshold,
            'average_order_value_definition': (
                'Non-cancelled stored order totals divided by non-cancelled order count'
            ),
            'payment_data_available': True,
            'revenue_source': 'payment_transactions' if has_payment_tx else 'paid_orders',
        },
    }
