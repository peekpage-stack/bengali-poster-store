"""
Admin Custom Permission Class
-----------------------------
Validates HttpOnly administrator cookies sent from the React Admin Panel.
Bypasses the default Django ORM auth table and confirms validity against MongoDB.
"""

from datetime import datetime, timezone
import jwt
from django.conf import settings
from pymongo.errors import PyMongoError
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.exceptions import APIException, AuthenticationFailed
from .mongo import get_admin_collection
from .roles import get_admin_role_id, get_role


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
                or admin_user.get('role', 'admin') not in ('admin', 'superadmin')
                or admin_user.get('is_active') is False
                or admin_user.get('active') is False
                or payload['token_version'] != admin_user.get('token_version', 0)
            ):
                raise AuthenticationFailed('Admin account is missing or no longer authorized.')

            # Server-side inactivity expiry enforcement (NEVER extended by polling/GET requests)
            now_utc = datetime.now(timezone.utc)
            token_exp_dt = datetime.fromtimestamp(payload['exp'], tz=timezone.utc)
            token_sid = payload.get('sid')
            stored_sid = admin_user.get('active_session_id')
            stored_expiry = admin_user.get('session_expires_at')
            if isinstance(stored_expiry, datetime):
                if stored_expiry.tzinfo is None:
                    stored_expiry = stored_expiry.replace(tzinfo=timezone.utc)
            else:
                stored_expiry = None

            if isinstance(token_sid, str) and token_sid and isinstance(stored_sid, str) and stored_sid:
                if token_sid != stored_sid:
                    raise AuthenticationFailed('Admin session is no longer active. Please log in again.')
                effective_expiry = min(token_exp_dt, stored_expiry) if stored_expiry else token_exp_dt
            else:
                effective_expiry = stored_expiry if (stored_expiry and not token_sid) else token_exp_dt

            if now_utc >= effective_expiry:
                raise AuthenticationFailed('Admin session expired due to inactivity. Please log in again.')

            if request.method not in ('GET', 'HEAD', 'OPTIONS', 'TRACE'):
                SessionAuthentication().enforce_csrf(request)

            request.admin_user = admin_user
            request.admin_token_payload = payload
            request.admin_session_expires_at = effective_expiry
            role_id = get_admin_role_id(admin_user)
            admin_role = get_role(role_id)
            if not admin_role:
                raise AuthenticationFailed('Administrator role is no longer available.')
            request.admin_role = admin_role
            is_auth_endpoint = request.path.startswith(
                (
                    '/api/admin-portal/verify',
                    '/api/admin-portal/logout',
                    '/api/admin-portal/session/',
                )
            )
            is_undo_endpoint = request.path.startswith('/api/admin-portal/undo')
            if (
                role_id != 'super_admin'
                and (
                    (
                        request.path.startswith('/api/admin-portal/roles')
                        and request.method != 'GET'
                    )
                    or request.path.startswith('/api/admin-portal/permissions')
                )
            ):
                return False
            required_permission = self.get_required_permission(request)
            if (
                role_id != 'super_admin'
                and not is_auth_endpoint
                and not is_undo_endpoint
                and required_permission not in ('profile', 'login_history')
                and (
                    not required_permission
                    or required_permission not in admin_role.get('permissions', [])
                )
            ):
                return False
            return True

        except jwt.ExpiredSignatureError:
            raise AuthenticationFailed('Admin session expired. Please log in again.')
        except jwt.PyJWTError:
            raise AuthenticationFailed('Invalid admin token signature.')
        except PyMongoError:
            raise AdminAuthenticationUnavailable()

    @staticmethod
    def get_required_permission(request):
        path = request.path.rstrip('/')
        if path.startswith('/api/admin-portal/admin-users'):
            return 'admin_users'
        if path.startswith('/api/admin-portal/permissions'):
            return 'admin_users'
        if path.startswith('/api/admin-portal/roles'):
            return 'admin_users' if request.method == 'GET' else 'roles'
        if path.startswith('/api/admin-portal/profile'):
            return 'profile'
        if path.startswith('/api/admin-portal/login-history'):
            return 'login_history'
        if path.startswith('/api/admin-portal/logs'):
            return 'activity_logs'
        if path.startswith('/api/admin-portal/reports'):
            return 'reports'
        if path.startswith('/api/admin-portal/payments') or path.startswith('/api/admin-portal/refunds'):
            return 'accounting'
        if path.startswith('/api/admin-portal/inventory'):
            return 'inventory'
        if path.startswith('/api/admin-portal/coupons'):
            return 'promotions'
        if path.startswith('/api/admin-portal/notifications'):
            return 'notifications'
        if path.startswith('/api/admin-portal/customers'):
            return 'customers'
        if path.startswith('/api/admin-portal/content') or path.startswith('/api/site-content'):
            return 'content'
        if path.startswith('/api/admin-portal/site-content'):
            return 'content'
        if path.startswith('/api/admin-portal/settings'):
            return 'admin_users'
        if path.startswith('/api/admin-portal/backups'):
            return 'backups'
        if path.startswith('/api/admin-portal/categories') or path.startswith('/api/admin-portal/collections'):
            return 'products'
        if path.startswith('/api/admin-portal/orders'):
            if any(part in path for part in ('/delivery', '/courier', '/notify-customer')):
                return 'delivery'
            return 'orders'
        if path.startswith('/api/orders/admin/'):
            if '/delivery/' in path:
                return 'delivery'
            return 'orders'
        if path.startswith('/api/products/manage'):
            return 'products'
        if path.startswith('/api/products/categories') or path.startswith('/api/products/collections'):
            return 'products'
        if path.startswith('/api/admin-portal/undo'):
            return None
        if path.startswith('/api/admin-portal/verify') or path.startswith('/api/admin-portal/logout') or path.startswith('/api/admin-portal/session'):
            return None
        return None