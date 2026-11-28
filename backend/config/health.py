import logging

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


@require_GET
@never_cache
def liveness(request):
    return JsonResponse({'status': 'ok'})


@require_GET
@never_cache
def readiness(request):
    if not database_is_ready():
        return JsonResponse({'status': 'not_ready'}, status=503)
    return JsonResponse({'status': 'ready'})
