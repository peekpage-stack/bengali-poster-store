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


def mongo_is_ready():
    """Lightweight ping against MongoDB admin authentication database (no secrets leaked)."""
    try:
        from apps.admin_auth.mongo import get_mongo_client
        get_mongo_client().admin.command('ping')
    except Exception as error:
        logger.error(
            'MongoDB readiness check failed.',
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
    """Indicates Django process is alive and serving requests."""
    return JsonResponse({'status': 'ok'})


@require_GET
@never_cache
def readiness(request):
    """
    Indicates critical dependencies (PostgreSQL, MongoDB, cache) are accessible.
    Never exposes credentials, URIs, or internal error messages.
    """
    db_ok = database_is_ready()
    mongo_ok = mongo_is_ready()
    cache_ok = cache_is_ready()

    overall_ok = db_ok and mongo_ok
    payload = {
        'status': 'ready' if overall_ok else 'not_ready',
        'database': 'ok' if db_ok else 'down',
        'mongodb': 'ok' if mongo_ok else 'down',
        'cache': 'ok' if cache_ok else 'degraded',
    }
    return JsonResponse(payload, status=200 if overall_ok else 503)
