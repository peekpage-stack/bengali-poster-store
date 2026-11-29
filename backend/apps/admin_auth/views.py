"""
Admin Authentication & Audit Views
----------------------------------
Handles:
1. AdminLoginView: Validates passwords via bcrypt and returns a signed HS256 JWT.
2. AdminVerifyTokenView: Confirms active sessions when refreshing the React Admin Panel.
3. AdminAuditLogsView: Retrieves the latest administrative audit trail from MongoDB.
"""

from datetime import datetime, timezone, timedelta
import logging
import bcrypt
import jwt
from django.conf import settings
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from pymongo.errors import PyMongoError
from rest_framework.authentication import SessionAuthentication
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny

from .mongo import get_admin_collection, get_admin_logs_collection
from .permissions import ADMIN_ACCESS_COOKIE_NAME, IsMongoDBAdminAuthenticated
from .roles import get_admin_role_id, get_role
from apps.accounts.throttles import (
    AdminLoginIPThrottle,
    AdminLoginSustainedThrottle,
    AdminLoginUsernameThrottle,
)

logger = logging.getLogger(__name__)


def _set_admin_access_cookie(response, token):
    response.set_cookie(
        ADMIN_ACCESS_COOKIE_NAME,
        token,
        max_age=settings.ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES * 60,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite='Lax',
        path='/api/',
    )
    return response


def _clear_admin_access_cookie(response):
    response.delete_cookie(
        ADMIN_ACCESS_COOKIE_NAME,
        path='/api/',
        samesite='Lax',
    )
    return response


class AdminCsrfTokenView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({'csrfToken': get_token(request._request)})


class AdminLoginView(APIView):
    """
    Authenticates an administrator against MongoDB Atlas.
    Method: POST
    Payload: { "username": "admin", "password": "your_password" }
    """
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [
        AdminLoginIPThrottle,
        AdminLoginSustainedThrottle,
        AdminLoginUsernameThrottle,
    ]

    def post(self, request):
        SessionAuthentication().enforce_csrf(request)
        username = request.data.get('username', '')
        password = request.data.get('password', '')

        if not isinstance(username, str) or not isinstance(password, str):
            return Response(
                {'error': 'Username and password are required.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        username = username.strip()
        if not username or not password:
            return Response(
                {'error': 'Username and password are required.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        admin_col = get_admin_collection()
        admin = admin_col.find_one({'username': username})
        password_hash = admin.get('password') if admin else None
        if (
            not admin
            or admin.get('role', 'admin') not in ('admin', 'superadmin')
            or admin.get('is_active') is False
            or admin.get('active') is False
            or not isinstance(password_hash, str)
        ):
            return Response(
                {'error': 'Invalid administrator username or password.'},
                status=status.HTTP_401_UNAUTHORIZED
            )
        try:
            password_matches = bcrypt.checkpw(
                password.encode('utf-8'),
                password_hash.encode('utf-8'),
            )
        except ValueError:
            password_matches = False
        if not password_matches:
            return Response(
                {'error': 'Invalid administrator username or password.'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        # Log this successful login into MongoDB audit logs
        logs_col = get_admin_logs_collection()
        logs_col.insert_one({
            'admin': username,
            'action': 'LOGIN',
            'timestamp': datetime.now(timezone.utc)
        })

        token_version = admin.get('token_version', 0)
        payload = {
            'username': admin['username'],
            'role': 'admin',
            'token_type': 'admin_access',
            'token_version': token_version,
            'iss': 'peekpage-admin-auth',
            'aud': 'peekpage-admin-api',
            'exp': datetime.now(timezone.utc) + timedelta(
                minutes=settings.ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES,
            ),
            'iat': datetime.now(timezone.utc),
        }
        token = jwt.encode(payload, settings.ADMIN_JWT_SIGNING_KEY, algorithm='HS256')

        response = Response({
            'message': 'Admin login successful',
            'admin': {
                'username': admin['username'],
                'role': admin.get('role', 'admin'),
                'admin_role': get_admin_role_id(admin),
                'role_name': get_role(get_admin_role_id(admin))['name'],
                'permissions': get_role(get_admin_role_id(admin))['permissions'],
            }
        }, status=status.HTTP_200_OK)
        return _set_admin_access_cookie(response, token)


class AdminVerifyTokenView(APIView):
    """
    Validates token integrity during browser reloads on the Admin Panel.
    Method: GET
    Authenticates with the HttpOnly administrator access cookie.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        return Response({
            'valid': True,
            'username': request.admin_user.get('username'),
            'role': request.admin_user.get('role', 'admin'),
            'admin_role': get_admin_role_id(request.admin_user),
            'role_name': request.admin_role['name'],
            'permissions': request.admin_role['permissions'],
            'full_name': request.admin_user.get('full_name', ''),
            'email': request.admin_user.get('email', ''),
        }, status=status.HTTP_200_OK)


class AdminLogoutView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        admin = request.admin_user
        result = get_admin_collection().update_one(
            {'_id': admin['_id'], 'role': {'$in': ['admin', 'superadmin']}},
            {'$inc': {'token_version': 1}},
        )
        if result.modified_count != 1:
            return _clear_admin_access_cookie(Response(
                {'detail': 'Administrator session is no longer active.'},
                status=status.HTTP_401_UNAUTHORIZED,
            ))

        try:
            get_admin_logs_collection().insert_one({
                'admin': admin['username'],
                'action': 'LOGOUT',
                'timestamp': datetime.now(timezone.utc),
            })
        except PyMongoError as error:
            logger.error(
                'MongoDB administrator logout audit write failed.',
                extra={'exception_type': type(error).__name__},
            )

        return _clear_admin_access_cookie(
            Response(status=status.HTTP_204_NO_CONTENT)
        )


@method_decorator(never_cache, name='dispatch')
class AdminAuditLogsView(APIView):
    """
    Fetches a limited number of recent administrative activity logs.
    Method: GET
    Authenticates with the HttpOnly administrator access cookie.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        try:
            limit = int(request.query_params.get('limit', '10'))
        except (TypeError, ValueError):
            return Response(
                {'detail': 'limit must be an integer between 1 and 50.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not 1 <= limit <= 50:
            return Response(
                {'detail': 'limit must be an integer between 1 and 50.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        projection = {
            '_id': 0,
            'admin': 1,
            'action': 1,
            'timestamp': 1,
            'poster_id': 1,
            'poster_title': 1,
            'order_id': 1,
            'previous_status': 1,
            'new_status': 1,
            'changed_fields': 1,
        }
        try:
            cursor = (
                get_admin_logs_collection()
                .find({}, projection)
                .sort('timestamp', -1)
                .limit(limit)
            )
            logs = []
            for entry in cursor:
                timestamp = entry.get('timestamp')
                if isinstance(timestamp, datetime):
                    if timestamp.tzinfo is None:
                        timestamp = timestamp.replace(tzinfo=timezone.utc)
                    timestamp = timestamp.isoformat()
                logs.append({
                    key: entry[key]
                    for key in projection
                    if key != '_id' and key in entry
                } | ({'timestamp': timestamp} if timestamp else {}))
        except PyMongoError as error:
            logger.error(
                'MongoDB administrator activity retrieval failed.',
                extra={'exception_type': type(error).__name__},
            )
            return Response(
                {
                    'available': False,
                    'logs': [],
                    'detail': 'Recent administrator activity is temporarily unavailable.',
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {'available': True, 'logs': logs},
            status=status.HTTP_200_OK,
        )