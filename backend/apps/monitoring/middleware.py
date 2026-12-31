import atexit
import collections
import os
import threading
import time
from .models import ApiRequestMetric

EXCLUDED_PREFIXES = (
    '/api/monitoring/',
    '/api/admin-portal/monitoring/',
    '/static/',
    '/media/',
    '/health/',
)

_BATCH_SIZE = max(1, int(os.getenv('MONITORING_METRICS_BATCH_SIZE', '50')))
_FLUSH_INTERVAL_SEC = max(1.0, float(os.getenv('MONITORING_METRICS_FLUSH_INTERVAL', '5.0')))
_MAX_BUFFER_SIZE = 2000

_buffer = collections.deque(maxlen=_MAX_BUFFER_SIZE)
_buffer_lock = threading.Lock()
_last_flush = time.monotonic()
_flushing = False


def flush_metrics_buffer():
    """Persists queued ApiRequestMetric entries in one single bulk_create() query."""
    global _last_flush, _flushing
    with _buffer_lock:
        if _flushing or not _buffer:
            return
        _flushing = True
        batch = list(_buffer)
        _buffer.clear()
        _last_flush = time.monotonic()

    try:
        ApiRequestMetric.objects.bulk_create(batch, batch_size=100)
    except Exception:
        # Telemetry must never disrupt customer traffic or leak memory
        pass
    finally:
        with _buffer_lock:
            _flushing = False


def _trigger_async_flush():
    thread = threading.Thread(target=flush_metrics_buffer, daemon=True)
    thread.start()


atexit.register(flush_metrics_buffer)


class MonitoringMetricsMiddleware:
    """
    High-throughput, non-blocking API latency and HTTP error tracker.
    Buffers metrics in memory and flushes asynchronously via bulk_create() so normal
    customer requests never suffer a synchronous PostgreSQL INSERT per call.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path or ''
        should_track = path.startswith('/api/') and not any(path.startswith(p) for p in EXCLUDED_PREFIXES)
        start = time.perf_counter() if should_track else None

        response = self.get_response(request)

        if should_track and start is not None:
            try:
                elapsed_ms = max(0.0, (time.perf_counter() - start) * 1000.0)
                status_code = int(getattr(response, 'status_code', 200))
                should_flush = False
                with _buffer_lock:
                    _buffer.append(ApiRequestMetric(
                        method=(request.method or 'GET')[:10],
                        path=path[:255],
                        status_code=status_code,
                        duration_ms=round(elapsed_ms, 2),
                        is_error=status_code >= 400,
                    ))
                    if len(_buffer) >= _BATCH_SIZE or (time.monotonic() - _last_flush) >= _FLUSH_INTERVAL_SEC:
                        should_flush = True
                if should_flush:
                    _trigger_async_flush()
            except Exception:
                pass

        return response
