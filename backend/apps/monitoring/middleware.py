import time
from .models import ApiRequestMetric

EXCLUDED_PREFIXES = (
    '/api/monitoring/',
    '/api/admin-portal/monitoring/',
    '/static/',
    '/media/',
    '/health/',
)


class MonitoringMetricsMiddleware:
    """
    Lightweight API latency and HTTP error tracker.
    All persistence is wrapped in try/except so monitoring can NEVER fail or break
    normal customer shopping or admin workflows.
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
                ApiRequestMetric.objects.create(
                    method=(request.method or 'GET')[:10],
                    path=path[:255],
                    status_code=status_code,
                    duration_ms=round(elapsed_ms, 2),
                    is_error=status_code >= 400,
                )
            except Exception:
                # Never disrupt user requests due to telemetry write errors
                pass

        return response
