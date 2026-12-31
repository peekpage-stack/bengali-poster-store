import logging

from django.core.cache import cache
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


logger = logging.getLogger(__name__)


def database_is_ready():
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except DatabaseError as error:
        logger.error(
            'PostgreSQL readiness check failed.',
            extra={'exception_type': type(error).__name__},
        )
        return False
    return True


def cache_is_ready():
    try:
        cache.set('__peekpage_health__', '1', timeout=10)
        return cache.get('__peekpage_health__') == '1'
    except Exception as error:
        logger.warning(
            'Cache backend check failed (graceful degradation active).',
            extra={'exception_type': type(error).__name__},
        )
        return False


@require_GET
@never_cache
def liveness(request):
    return JsonResponse({'status': 'ok'})


@require_GET
@never_cache
def readiness(request):
    db_ok = database_is_ready()
    if not db_ok:
        return JsonResponse({'status': 'not_ready', 'database': 'down'}, status=503)
    cache_ok = cache_is_ready()
    return JsonResponse({
        'status': 'ready',
        'database': 'ok',
        'cache': 'ok' if cache_ok else 'degraded',
    })
