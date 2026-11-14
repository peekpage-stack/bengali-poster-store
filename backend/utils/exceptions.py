"""
Custom Unified API Exception Handler
------------------------------------
Intercepts DRF and unhandled exceptions to return consistent, structured JSON responses
across all customer and admin API endpoints[cite: 1].
"""

from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status


def custom_api_exception_handler(exc, context):
    """
    Wraps standard DRF error responses into a standardized envelope:
    {
        "success": false,
        "status_code": 400,
        "errors": { ... }
    }
    """
    # Call REST framework's default exception handler first to get the standard response
    response = exception_handler(exc, context)

    if response is not None:
        # Standardize DRF validation and permission errors
        custom_data = {
            'success': False,
            'status_code': response.status_code,
            'errors': response.data
        }
        response.data = custom_data
    else:
        # Handle unhandled server exceptions (HTTP 500)
        response = Response(
            {
                'success': False,
                'status_code': status.HTTP_500_INTERNAL_SERVER_ERROR,
                'errors': {
                    'detail': 'An unexpected server error occurred. Please check server logs.'
                }
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    return response