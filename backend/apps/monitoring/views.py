from datetime import datetime, timedelta
import shutil
import time
from urllib.parse import urlsplit

from django.db import connection
from django.db.models import Avg, Count, F, Q
from django.db.models.functions import TruncDate, TruncHour
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from apps.orders.models import Order
from apps.payments.models import PaymentTransaction
from .models import ApiRequestMetric, MonitoringEvent, VisitorSession

try:
    import psutil  # Optional — gracefully reported as "Not Available" if absent
except ImportError:
    psutil = None

ALLOWED_EVENTS = {'page_view', 'product_view', 'collection_view', 'add_to_cart', 'checkout_start'}
ALLOWED_DEVICES = {'Desktop', 'Mobile', 'Tablet', 'Bot', 'Unknown'}
ACTIVE_WINDOW_MINUTES = 5


def _safe_referrer_host(raw):
    if not raw:
        return ''
    raw = str(raw).strip()[:300]
    try:
        parsed = urlsplit(raw)
        host = (parsed.hostname or '').lower()
        return host[:150]
    except Exception:
        return ''


def _parse_range(params):
    now = timezone.now()
    range_key = (params.get('range') or 'today').strip().lower()
    raw_from = (params.get('from') or '').strip()
    raw_to = (params.get('to') or '').strip()

    if range_key == 'custom' and raw_from and raw_to:
        try:
            start_dt = timezone.make_aware(datetime.strptime(raw_from, '%Y-%m-%d'))
            end_dt = timezone.make_aware(datetime.strptime(raw_to, '%Y-%m-%d')) + timedelta(days=1)
            return start_dt, min(end_dt, now + timedelta(minutes=1)), 'custom'
        except ValueError:
            pass

    if range_key == '7d':
        return now - timedelta(days=7), now, '7d'
    if range_key == '30d':
        return now - timedelta(days=30), now, '30d'
    if range_key == '90d':
        return now - timedelta(days=90), now, '90d'

    start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return start_of_today, now, 'today'


def _ping_postgres():
    t0 = time.perf_counter()
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
        return {
            'status': 'Online',
            'latency_ms': round((time.perf_counter() - t0) * 1000.0, 2),
        }
    except Exception as exc:
        return {'status': 'Offline', 'latency_ms': None, 'error': str(exc)[:140]}


def _ping_mongodb():
    t0 = time.perf_counter()
    try:
        from apps.admin_auth.mongo import get_mongo_client
        client = get_mongo_client()
        client.admin.command('ping')
        return {
            'status': 'Online',
            'latency_ms': round((time.perf_counter() - t0) * 1000.0, 2),
        }
    except Exception as exc:
        return {'status': 'Offline', 'latency_ms': None, 'error': str(exc)[:140]}


def _collect_health_snapshot():
    now = timezone.now()
    last_hour = now - timedelta(hours=1)
    pg = _ping_postgres()
    mongo = _ping_mongodb()

    api_qs = ApiRequestMetric.objects.filter(created_at__gte=last_hour)
    api_total = api_qs.count()
    err_4xx = api_qs.filter(status_code__gte=400, status_code__lt=500).count()
    err_5xx = api_qs.filter(status_code__gte=500).count()
    avg_ms = api_qs.aggregate(avg=Avg('duration_ms'))['avg']
    avg_ms = round(float(avg_ms), 2) if avg_ms is not None else 0.0
    error_rate = round(((err_4xx + err_5xx) / api_total) * 100.0, 2) if api_total else 0.0

    try:
        usage = shutil.disk_usage('.')
        disk_info = {
            'status': 'Critical' if (usage.used / usage.total) > 0.92 else ('Warning' if (usage.used / usage.total) > 0.8 else 'Online'),
            'total_gb': round(usage.total / (1024 ** 3), 2),
            'used_gb': round(usage.used / (1024 ** 3), 2),
            'free_gb': round(usage.free / (1024 ** 3), 2),
            'used_percent': round((usage.used / usage.total) * 100.0, 1),
        }
    except Exception:
        disk_info = {'status': 'Not Available', 'total_gb': None, 'used_gb': None, 'free_gb': None, 'used_percent': None}

    if psutil is not None:
        try:
            cpu_pct = round(float(psutil.cpu_percent(interval=None)), 1)
            mem = psutil.virtual_memory()
            cpu_info = {'status': 'Critical' if cpu_pct > 90 else ('Warning' if cpu_pct > 75 else 'Online'), 'percent': cpu_pct}
            ram_info = {
                'status': 'Critical' if mem.percent > 90 else ('Warning' if mem.percent > 80 else 'Online'),
                'percent': round(float(mem.percent), 1),
                'used_gb': round(mem.used / (1024 ** 3), 2),
                'total_gb': round(mem.total / (1024 ** 3), 2),
            }
        except Exception:
            cpu_info = {'status': 'Not Available', 'percent': None}
            ram_info = {'status': 'Not Available', 'percent': None, 'used_gb': None, 'total_gb': None}
    else:
        cpu_info = {'status': 'Not Available', 'percent': None, 'note': 'psutil not installed on host'}
        ram_info = {'status': 'Not Available', 'percent': None, 'used_gb': None, 'total_gb': None, 'note': 'psutil not installed on host'}

    if pg['status'] != 'Online' or mongo['status'] != 'Online':
        overall = 'Degraded' if pg['status'] == 'Online' else 'Offline'
    elif err_5xx > 0 and api_total > 0 and (err_5xx / api_total) > 0.1:
        overall = 'Degraded'
    else:
        overall = 'Online'

    return {
        'overall_status': overall,
        'backend_status': 'Online',
        'postgres': pg,
        'mongodb': mongo,
        'cpu': cpu_info,
        'ram': ram_info,
        'disk': disk_info,
        'api_last_hour': {
            'total_requests': api_total,
            'avg_response_ms': avg_ms,
            'error_4xx': err_4xx,
            'error_5xx': err_5xx,
            'error_rate_percent': error_rate,
        },
        'checked_at': now.isoformat(),
    }


class MonitoringTrackView(APIView):
    """
    POST /api/monitoring/track/
    Lightweight anonymous beacon endpoint called by the customer frontend.
    Always fails gracefully without slowing or disrupting customer shopping.
    """
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            data = request.data if isinstance(request.data, dict) else {}
            session_key = str(data.get('session_id') or '').strip()[:80]
            if not session_key or len(session_key) < 8:
                return Response({'ok': False}, status=status.HTTP_200_OK)

            event_type = str(data.get('event_type') or 'page_view').strip().lower()
            if event_type not in ALLOWED_EVENTS:
                event_type = 'page_view'

            path = str(data.get('path') or '/').strip()[:255]
            if not path.startswith('/'):
                path = '/' + path

            device_type = str(data.get('device_type') or 'Unknown').strip().title()
            if device_type not in ALLOWED_DEVICES:
                device_type = 'Unknown'

            browser = str(data.get('browser') or 'Unknown').strip()[:60]
            os_name = str(data.get('os_name') or 'Unknown').strip()[:60]
            referrer_host = _safe_referrer_host(data.get('referrer'))
            target_label = str(data.get('target_label') or '').strip()[:180]
            is_returning = bool(data.get('is_returning', False))
            now = timezone.now()

            session, created = VisitorSession.objects.get_or_create(
                session_key=session_key,
                defaults={
                    'entry_path': path,
                    'current_path': path,
                    'device_type': device_type,
                    'browser': browser,
                    'os_name': os_name,
                    'referrer_host': referrer_host,
                    'is_returning': is_returning,
                    'page_views_count': 1 if event_type in ('page_view', 'product_view', 'collection_view') else 0,
                    'started_at': now,
                    'last_seen_at': now,
                },
            )
            if not created:
                session.current_path = path
                session.last_seen_at = now
                if device_type != 'Unknown':
                    session.device_type = device_type
                if browser != 'Unknown':
                    session.browser = browser
                if os_name != 'Unknown':
                    session.os_name = os_name
                if not session.referrer_host and referrer_host:
                    session.referrer_host = referrer_host
                update_fields = ['current_path', 'last_seen_at', 'device_type', 'browser', 'os_name', 'referrer_host']
                if event_type in ('page_view', 'product_view', 'collection_view'):
                    session.page_views_count = (session.page_views_count or 0) + 1
                    update_fields.append('page_views_count')
                session.save(update_fields=update_fields)

            MonitoringEvent.objects.create(
                session=session,
                event_type=event_type,
                path=path,
                target_label=target_label,
                referrer_host=referrer_host or session.referrer_host,
                device_type=session.device_type,
                created_at=now,
            )
        except Exception:
            pass
        return Response({'ok': True}, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class MonitoringOverviewView(APIView):
    """
    GET /api/admin-portal/monitoring/overview/?range=today|7d|30d|90d|custom&from=&to=
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        start_dt, end_dt, range_key = _parse_range(request.query_params)
        now = timezone.now()
        active_cutoff = now - timedelta(minutes=ACTIVE_WINDOW_MINUTES)

        sessions_qs = VisitorSession.objects.filter(last_seen_at__gte=start_dt, last_seen_at__lte=end_dt)
        events_qs = MonitoringEvent.objects.filter(created_at__gte=start_dt, created_at__lte=end_dt)
        api_qs = ApiRequestMetric.objects.filter(created_at__gte=start_dt, created_at__lte=end_dt)

        active_visitors = VisitorSession.objects.filter(last_seen_at__gte=active_cutoff).count()
        sessions_count = sessions_qs.count()
        returning_count = sessions_qs.filter(is_returning=True).count()
        new_count = max(0, sessions_count - returning_count)

        pv_events = events_qs.filter(event_type__in=['page_view', 'product_view', 'collection_view'])
        total_page_views = pv_events.count()
        product_views = events_qs.filter(event_type='product_view').count()
        collection_views = events_qs.filter(event_type='collection_view').count()
        add_to_cart_count = events_qs.filter(event_type='add_to_cart').count()
        checkout_starts = events_qs.filter(event_type='checkout_start').count()

        # Avg session duration & bounce rate computed purely from recorded sessions
        session_rows = list(sessions_qs.values('started_at', 'last_seen_at', 'page_views_count')[:1000])
        if session_rows:
            total_dur = sum(max(0.0, (r['last_seen_at'] - r['started_at']).total_seconds()) for r in session_rows)
            avg_session_duration_sec = round(total_dur / len(session_rows), 1)
            bounced = sum(1 for r in session_rows if (r['page_views_count'] or 0) <= 1)
            bounce_rate = round((bounced / len(session_rows)) * 100.0, 1)
        else:
            avg_session_duration_sec = 0.0
            bounce_rate = 0.0

        # Real order & verified payment metrics (never frontend-reported!)
        orders_qs = Order.objects.filter(created_at__gte=start_dt, created_at__lte=end_dt, is_deleted=False)
        orders_placed = orders_qs.count()
        payments_qs = PaymentTransaction.objects.filter(created_at__gte=start_dt, created_at__lte=end_dt)
        payments_success = payments_qs.filter(status='SUCCESS').count()
        payments_failed = payments_qs.filter(status='FAILED').count()
        conversion_rate = round((orders_placed / sessions_count) * 100.0, 2) if sessions_count else 0.0

        # API metrics
        api_total = api_qs.count()
        api_errors = api_qs.filter(is_error=True).count()
        api_avg_ms = api_qs.aggregate(avg=Avg('duration_ms'))['avg']
        api_avg_ms = round(float(api_avg_ms), 2) if api_avg_ms is not None else 0.0
        api_error_rate = round((api_errors / api_total) * 100.0, 2) if api_total else 0.0

        # Top pages
        top_pages = list(
            pv_events.values('path')
            .annotate(views=Count('id'))
            .order_by('-views')[:10]
        )

        # Device breakdown
        device_breakdown = list(
            sessions_qs.values('device_type')
            .annotate(count=Count('id'))
            .order_by('-count')
        )

        # Traffic sources (referrer host, empty -> Direct)
        raw_sources = list(
            sessions_qs.values('referrer_host')
            .annotate(count=Count('id'))
            .order_by('-count')[:10]
        )
        traffic_sources = [
            {'source': row['referrer_host'] or 'Direct', 'count': row['count']}
            for row in raw_sources
        ]

        # Time-series chart (hourly for today, daily otherwise)
        if range_key == 'today':
            series_qs = (
                pv_events.annotate(bucket=TruncHour('created_at'))
                .values('bucket')
                .annotate(views=Count('id'))
                .order_by('bucket')
            )
            traffic_series = [
                {'label': row['bucket'].strftime('%H:00') if row['bucket'] else '', 'views': row['views']}
                for row in series_qs
            ]
        else:
            series_qs = (
                pv_events.annotate(bucket=TruncDate('created_at'))
                .values('bucket')
                .annotate(views=Count('id'))
                .order_by('bucket')
            )
            traffic_series = [
                {'label': row['bucket'].strftime('%d %b') if row['bucket'] else '', 'views': row['views']}
                for row in series_qs
            ]

        health = _collect_health_snapshot()

        return Response({
            'range': range_key,
            'window_start': start_dt.isoformat(),
            'window_end': end_dt.isoformat(),
            'generated_at': now.isoformat(),
            'kpis': {
                'website_status': health['overall_status'],
                'active_visitors': active_visitors,
                'sessions_count': sessions_count,
                'unique_visitors': sessions_count,
                'new_visitors': new_count,
                'returning_visitors': returning_count,
                'page_views': total_page_views,
                'avg_session_duration_sec': avg_session_duration_sec,
                'bounce_rate_percent': bounce_rate,
                'api_requests': api_total,
                'server_response_ms': api_avg_ms,
                'api_error_rate_percent': api_error_rate,
                'database_status': health['postgres']['status'],
                'mongodb_status': health['mongodb']['status'],
            },
            'funnel': {
                'product_views': product_views,
                'collection_views': collection_views,
                'add_to_cart': add_to_cart_count,
                'checkout_starts': checkout_starts,
                'orders_placed': orders_placed,
                'payments_success': payments_success,
                'payments_failed': payments_failed,
                'conversion_rate_percent': conversion_rate,
            },
            'top_pages': top_pages,
            'device_breakdown': device_breakdown,
            'traffic_sources': traffic_sources,
            'traffic_series': traffic_series,
            'health': health,
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class MonitoringLiveVisitorsView(APIView):
    """GET /api/admin-portal/monitoring/live-visitors/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        now = timezone.now()
        active_cutoff = now - timedelta(minutes=ACTIVE_WINDOW_MINUTES)
        active_qs = VisitorSession.objects.filter(last_seen_at__gte=active_cutoff).order_by('-last_seen_at')[:50]
        recent_qs = VisitorSession.objects.order_by('-last_seen_at')[:25]

        def _ser(s, is_active):
            return {
                'id': s.session_key[:10],
                'current_path': s.current_path,
                'entry_path': s.entry_path,
                'device_type': s.device_type,
                'browser': s.browser,
                'os_name': s.os_name,
                'referrer': s.referrer_host or 'Direct',
                'is_returning': s.is_returning,
                'page_views': s.page_views_count,
                'started_at': s.started_at.isoformat() if s.started_at else None,
                'last_seen_at': s.last_seen_at.isoformat() if s.last_seen_at else None,
                'active': is_active,
            }

        return Response({
            'active_count': VisitorSession.objects.filter(last_seen_at__gte=active_cutoff).count(),
            'active_window_minutes': ACTIVE_WINDOW_MINUTES,
            'active_visitors': [_ser(s, True) for s in active_qs],
            'recent_sessions': [_ser(s, s.last_seen_at >= active_cutoff) for s in recent_qs],
            'checked_at': now.isoformat(),
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class MonitoringHealthView(APIView):
    """GET /api/admin-portal/monitoring/health/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        return Response(_collect_health_snapshot(), status=status.HTTP_200_OK)
