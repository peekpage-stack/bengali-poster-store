"""
Admin Custom Permission Class
-----------------------------
Validates HttpOnly administrator cookies sent from the React Admin Panel.
Bypasses the default Django ORM auth table and confirms validity against MongoDB.
"""

import jwt
from django.conf import settings
from pymongo.errors import PyMongoError
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.exceptions import APIException, AuthenticationFailed
from .mongo import get_admin_collection


ADMIN_ACCESS_COOKIE_NAME = 'peekpage_admin_access'


class AdminAuthenticationUnavailable(APIException):
    status_code = 503
    default_detail = 'Administrator authentication is temporarily unavailable.'
    default_code = 'admin_authentication_unavailable'


class IsMongoDBAdminAuthenticated(BasePermission):
    """
    Custom permission for admin-only endpoints (/api/products/manage/, /api/orders/admin/, etc.).
    Steps:
    1. Extracts the HttpOnly administrator access cookie.
    2. Decodes an administrator-only token with its dedicated signing key.
    3. Confirms role == 'admin' in token payload.
    4. Validates that the username still exists inside MongoDB Atlas.
    5. Injects request.admin_user into the request lifecycle.
    """

    def has_permission(self, request, view):
        token = request.COOKIES.get(ADMIN_ACCESS_COOKIE_NAME)
        if not token:
            raise AuthenticationFailed('Admin authorization token is missing or malformed.')

        try:
            payload = jwt.decode(
                token,
                settings.ADMIN_JWT_SIGNING_KEY,
                algorithms=['HS256'],
                issuer='peekpage-admin-auth',
                audience='peekpage-admin-api',
                options={
                    'require': [
                        'exp',
                        'iat',
                        'username',
                        'role',
                        'token_type',
                        'token_version',
                    ],
                },
            )
            if (
                payload.get('role') != 'admin'
                or payload.get('token_type') != 'admin_access'
                or not isinstance(payload.get('token_version'), int)
            ):
                raise AuthenticationFailed('Access forbidden: Insufficient admin permissions.')

            username = payload.get('username')
            if not isinstance(username, str) or not username.strip():
                raise AuthenticationFailed('Invalid token payload: missing username.')

            admin_col = get_admin_collection()
            admin_user = admin_col.find_one({'username': username})

            if (
                not admin_user
                or admin_user.get('role', 'admin') != 'admin'
                or admin_user.get('is_active') is False
                or admin_user.get('active') is False
                or payload['token_version'] != admin_user.get('token_version', 0)
            ):
                raise AuthenticationFailed('Admin account is missing or no longer authorized.')

            if request.method not in ('GET', 'HEAD', 'OPTIONS', 'TRACE'):
                SessionAuthentication().enforce_csrf(request)

            request.admin_user = admin_user
            return True

        except jwt.ExpiredSignatureError:
            raise AuthenticationFailed('Admin session expired. Please log in again.')
        except jwt.PyJWTError:
            raise AuthenticationFailed('Invalid admin token signature.')
        except PyMongoError:
            raise AdminAuthenticationUnavailable()