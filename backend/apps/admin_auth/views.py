"""
Admin Authentication & Audit Views
----------------------------------
Handles:
1. AdminLoginView: Validates passwords via bcrypt and returns a signed HS256 JWT.
2. AdminVerifyTokenView: Confirms active sessions when refreshing the React Admin Panel.
3. AdminAuditLogsView: Retrieves the latest administrative audit trail from MongoDB.
"""

import csv
from datetime import datetime, timezone, timedelta
import hashlib
from io import StringIO
import logging
import uuid
from zoneinfo import ZoneInfo
import bcrypt
import jwt
from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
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
from .captcha import generate_admin_captcha, verify_admin_captcha
from apps.accounts.throttles import (
    AdminCaptchaIPThrottle,
    AdminLoginIPThrottle,
    AdminLoginSustainedThrottle,
    AdminLoginUsernameThrottle,
)

logger = logging.getLogger(__name__)


def _build_admin_access_token(admin, *, issued_at, expires_at, session_id=None):
    token_version = admin.get('token_version', 0)
    payload = {
        'username': admin['username'],
        'role': 'admin',
        'token_type': 'admin_access',
        'token_version': token_version,
        'iss': 'peekpage-admin-auth',
        'aud': 'peekpage-admin-api',
        'exp': expires_at,
        'iat': issued_at,
    }
    if session_id:
        payload['sid'] = session_id
    return jwt.encode(payload, settings.ADMIN_JWT_SIGNING_KEY, algorithm='HS256')


def _session_payload(expires_at, server_time=None):
    now = server_time or datetime.now(timezone.utc)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return {
        'session_expires_at': expires_at.isoformat(),
        'server_time': now.isoformat(),
        'inactivity_timeout_seconds': int(settings.ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES * 60),
    }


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


@method_decorator(never_cache, name='dispatch')
class AdminCaptchaChallengeView(APIView):
    """
    GET /api/admin-portal/captcha/
    Generates a calculation (math) CAPTCHA challenge for the Admin Panel
    login page. Passing ?previous_challenge_id=<id> invalidates the previous
    challenge immediately.
    """
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AdminCaptchaIPThrottle]

    def get(self, request):
        from utils.rate_limiting.config import ClientIdentityResolver
        client_ip = ClientIdentityResolver.get_trusted_client_ip(request)
        previous_id = request.query_params.get('previous_challenge_id', '').strip() or None
        challenge = generate_admin_captcha(client_ip, previous_challenge_id=previous_id)
        return Response(challenge, status=status.HTTP_200_OK)


_ADMIN_DUMMY_HASH = bcrypt.hashpw(b'AdminDummyConstantTimeSecret!2026', bcrypt.gensalt(rounds=12))
ADMIN_MAX_FAILED_ATTEMPTS = getattr(settings, 'ADMIN_LOGIN_MAX_FAILED_ATTEMPTS', 5)
ADMIN_FAILED_WINDOW_SECONDS = getattr(settings, 'ADMIN_LOGIN_FAILED_WINDOW_SECONDS', 15 * 60)
ADMIN_INITIAL_LOCKOUT_SECONDS = getattr(settings, 'ADMIN_LOGIN_INITIAL_LOCKOUT_SECONDS', 15 * 60)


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

    @staticmethod
    def _record_admin_failure(username, client_ip, reason):
        norm = username.lower()
        digest = hashlib.sha256(norm.encode('utf-8')).hexdigest()
        fail_key = f'admin_auth:fail:{digest}'
        lock_key = f'admin_auth:lock:{digest}'
        streak_key = f'admin_auth:streak:{digest}'

        try:
            fails = cache.incr(fail_key)
        except ValueError:
            cache.set(fail_key, 1, timeout=ADMIN_FAILED_WINDOW_SECONDS)
            fails = 1

        locked = False
        lockout_seconds = 0
        if fails >= ADMIN_MAX_FAILED_ATTEMPTS:
            try:
                streak = cache.incr(streak_key)
            except ValueError:
                cache.set(streak_key, 1, timeout=24 * 3600)
                streak = 1
            lockout_seconds = min(ADMIN_INITIAL_LOCKOUT_SECONDS * (2 ** (streak - 1)), 24 * 3600)
            cache.set(lock_key, int(datetime.now(timezone.utc).timestamp()) + lockout_seconds, timeout=lockout_seconds)
            cache.delete(fail_key)
            locked = True

        try:
            get_admin_logs_collection().insert_one({
                'admin': username or 'unknown',
                'action': 'ADMIN_LOCKOUT_TRIGGERED' if locked else 'ADMIN_LOGIN_FAILED',
                'result': 'failure',
                'success': False,
                'reason': reason,
                'ip_address': client_ip,
                'timestamp': datetime.now(timezone.utc),
            })
        except PyMongoError:
            pass
        return locked, lockout_seconds

    def post(self, request):
        from utils.rate_limiting.config import ClientIdentityResolver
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

        client_ip = ClientIdentityResolver.get_trusted_client_ip(request)

        # Validate calculation CAPTCHA server-side BEFORE checking credentials
        captcha_id = request.data.get('captcha_id')
        captcha_answer = request.data.get('captcha_answer')
        captcha_ok, captcha_code, captcha_error = verify_admin_captcha(
            captcha_id,
            captcha_answer,
            client_ip,
        )
        if not captcha_ok:
            try:
                get_admin_logs_collection().insert_one({
                    'admin': username or 'unknown',
                    'action': 'ADMIN_CAPTCHA_FAILED',
                    'result': 'failure',
                    'success': False,
                    'reason': captcha_code,
                    'ip_address': client_ip,
                    'timestamp': datetime.now(timezone.utc),
                })
            except PyMongoError:
                pass
            return Response(
                {'error': captcha_error, 'code': captcha_code},
                status=status.HTTP_400_BAD_REQUEST,
            )

        digest = hashlib.sha256(username.lower().encode('utf-8')).hexdigest()
        lock_expiry = cache.get(f'admin_auth:lock:{digest}')
        now_ts = int(datetime.now(timezone.utc).timestamp())
        if lock_expiry and int(lock_expiry) > now_ts:
            retry_after = int(lock_expiry) - now_ts
            resp = Response(
                {
                    'error': 'Too many failed administrator login attempts. Please try again later.',
                    'retry_after': retry_after,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
            resp['Retry-After'] = str(retry_after)
            return resp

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
            # Constant-time dummy bcrypt check to mitigate username enumeration via timing
            try:
                bcrypt.checkpw(password.encode('utf-8'), _ADMIN_DUMMY_HASH)
            except ValueError:
                pass
            locked, lockout_seconds = self._record_admin_failure(username, client_ip, 'invalid_account_or_inactive')
            if locked:
                resp = Response(
                    {
                        'error': 'Too many failed administrator login attempts. Account temporarily locked.',
                        'retry_after': lockout_seconds,
                    },
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )
                resp['Retry-After'] = str(lockout_seconds)
                return resp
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
            locked, lockout_seconds = self._record_admin_failure(username, client_ip, 'invalid_password')
            if locked:
                resp = Response(
                    {
                        'error': 'Too many failed administrator login attempts. Account temporarily locked.',
                        'retry_after': lockout_seconds,
                    },
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )
                resp['Retry-After'] = str(lockout_seconds)
                return resp
            return Response(
                {'error': 'Invalid administrator username or password.'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        # Clear failed-attempt counters on successful login
        cache.delete(f'admin_auth:fail:{digest}')
        cache.delete(f'admin_auth:lock:{digest}')
        cache.delete(f'admin_auth:streak:{digest}')

        now_utc = datetime.now(timezone.utc).replace(microsecond=0)
        expires_at = now_utc + timedelta(minutes=settings.ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES)
        session_id = uuid.uuid4().hex

        if '_id' in admin:
            try:
                admin_col.update_one(
                    {'_id': admin['_id']},
                    {'$set': {
                        'active_session_id': session_id,
                        'session_last_activity_at': now_utc,
                        'session_expires_at': expires_at,
                    }},
                )
            except PyMongoError:
                logger.warning('Could not persist MongoDB admin inactivity expiry metadata.')

        # Log this successful login into MongoDB audit logs
        logs_col = get_admin_logs_collection()
        logs_col.insert_one({
            'admin': username,
            'action': 'LOGIN',
            'timestamp': now_utc
        })

        token = _build_admin_access_token(
            admin,
            issued_at=now_utc,
            expires_at=expires_at,
            session_id=session_id,
        )

        response = Response({
            'message': 'Admin login successful',
            **_session_payload(expires_at, now_utc),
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
    NOTE: Does NOT reset the inactivity timeout.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        now_utc = datetime.now(timezone.utc).replace(microsecond=0)
        expires_at = getattr(request, 'admin_session_expires_at', None) or (
            now_utc + timedelta(minutes=settings.ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES)
        )
        return Response({
            'valid': True,
            **_session_payload(expires_at, now_utc),
            'username': request.admin_user.get('username'),
            'role': request.admin_user.get('role', 'admin'),
            'admin_role': get_admin_role_id(request.admin_user),
            'role_name': request.admin_role['name'],
            'permissions': request.admin_role['permissions'],
            'full_name': request.admin_user.get('full_name', ''),
            'email': request.admin_user.get('email', ''),
        }, status=status.HTTP_200_OK)


class AdminSessionActivityView(APIView):
    """
    POST /api/admin-portal/session/activity/
    Extends an ACTIVE (non-expired) admin session after genuine admin interaction
    or clicking "Continue Working". Background polling must NEVER call this endpoint.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        admin = request.admin_user
        payload = getattr(request, 'admin_token_payload', {}) or {}
        now_utc = datetime.now(timezone.utc).replace(microsecond=0)
        current_expiry = getattr(request, 'admin_session_expires_at', None)

        if current_expiry is None or now_utc >= current_expiry:
            return _clear_admin_access_cookie(Response(
                {'detail': 'Admin session expired due to inactivity. Please log in again.'},
                status=status.HTTP_401_UNAUTHORIZED,
            ))

        new_expiry = now_utc + timedelta(minutes=settings.ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES)
        session_id = payload.get('sid') if isinstance(payload.get('sid'), str) else None
        if not session_id:
            session_id = uuid.uuid4().hex

        update_filter = {
            '_id': admin['_id'],
            'role': {'$in': ['admin', 'superadmin']},
            'token_version': admin.get('token_version', 0),
        }
        if isinstance(admin.get('active_session_id'), str) and payload.get('sid'):
            update_filter['active_session_id'] = payload['sid']
        if isinstance(admin.get('session_expires_at'), datetime):
            update_filter['session_expires_at'] = {'$gt': now_utc}

        try:
            result = get_admin_collection().update_one(
                update_filter,
                {'$set': {
                    'active_session_id': session_id,
                    'session_last_activity_at': now_utc,
                    'session_expires_at': new_expiry,
                }},
            )
            if getattr(result, 'matched_count', 1) == 0:
                return _clear_admin_access_cookie(Response(
                    {'detail': 'Admin session expired due to inactivity. Please log in again.'},
                    status=status.HTTP_401_UNAUTHORIZED,
                ))
        except PyMongoError:
            return Response(
                {'detail': 'Administrator authentication is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        new_token = _build_admin_access_token(
            admin,
            issued_at=now_utc,
            expires_at=new_expiry,
            session_id=session_id,
        )
        response = Response({
            'valid': True,
            **_session_payload(new_expiry, now_utc),
        }, status=status.HTTP_200_OK)
        return _set_admin_access_cookie(response, new_token)


class AdminLogoutView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        admin = request.admin_user
        result = get_admin_collection().update_one(
            {'_id': admin['_id'], 'role': {'$in': ['admin', 'superadmin']}},
            {
                '$inc': {'token_version': 1},
                '$unset': {
                    'active_session_id': '',
                    'session_last_activity_at': '',
                    'session_expires_at': '',
                },
            },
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


IST_TZ = ZoneInfo('Asia/Kolkata')


def _infer_log_module(action):
    act = str(action or '').upper()
    if act.startswith('UNDO_'):
        return 'Undo'
    if act.startswith('ORDER_') or act.startswith('COURIER_') or act.startswith('RETURN_') or act == 'CUSTOMER_NOTIFIED':
        return 'Orders'
    if act.startswith('CUSTOMER_'):
        return 'Customers'
    if act.startswith('PRODUCT_') or act.startswith('POSTER_'):
        return 'Products'
    if act.startswith('STOCK_') or act.startswith('INVENTORY_'):
        return 'Inventory'
    if act.startswith('CATEGORY_') or act.startswith('COLLECTION_'):
        return 'Categories'
    if act.startswith('COUPON_'):
        return 'Promotions'
    if act.startswith('PAYMENT_') or act.startswith('REFUND_'):
        return 'Payments'
    if act.startswith('STORE_SETTINGS_'):
        return 'Settings'
    if act.startswith('SITE_CONTENT_') or act.startswith('SOCIAL_MEDIA_'):
        return 'Content'
    if act.startswith('NOTIFICATION'):
        return 'Notifications'
    if act.startswith('BACKUP_'):
        return 'Backups'
    if 'ADMIN_' in act or 'LOGIN' in act or 'LOGOUT' in act or 'ROLE' in act:
        return 'Admin & Auth'
    return 'System'


def _infer_log_result(entry):
    if entry.get('success') is False or str(entry.get('result', '')).lower() == 'failure':
        return 'failure'
    act = str(entry.get('action') or '').upper()
    if act.endswith('_FAILED') or act.startswith('FAILED_'):
        return 'failure'
    return 'success'


def _extract_record_id(entry):
    for key in ('record_id', 'order_id', 'customer_id', 'poster_id', 'coupon_id', 'target_admin_id', 'action_id'):
        val = entry.get(key)
        if val is not None and str(val).strip() != '':
            return str(val)
    if isinstance(entry.get('ids'), list) and entry['ids']:
        return ', '.join(str(x) for x in entry['ids'][:5]) + ('…' if len(entry['ids']) > 5 else '')
    if isinstance(entry.get('order_ids'), list) and entry['order_ids']:
        return ', '.join(str(x) for x in entry['order_ids'][:5]) + ('…' if len(entry['order_ids']) > 5 else '')
    return ''


def _build_log_description(entry, module, record_id):
    if entry.get('description'):
        return str(entry['description'])
    act = str(entry.get('action') or 'ACTION')
    parts = [act.replace('_', ' ').title()]
    if entry.get('poster_title'):
        parts.append(f'"{entry["poster_title"]}"')
    elif entry.get('customer_email'):
        parts.append(entry['customer_email'])
    elif record_id:
        parts.append(f'#{record_id}')
    if entry.get('target_status'):
        parts.append(f'→ {entry["target_status"]}')
    elif entry.get('reason'):
        parts.append(f'({entry["reason"]})')
    return ' '.join(parts)


def _format_audit_entry(entry):
    timestamp = entry.get('timestamp')
    ts_iso = ''
    ts_ist = ''
    if isinstance(timestamp, datetime):
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        ts_iso = timestamp.isoformat()
        ts_ist = timestamp.astimezone(IST_TZ).strftime('%d %b %Y, %I:%M:%S %p IST')

    action = entry.get('action', '')
    module = _infer_log_module(action)
    record_id = _extract_record_id(entry)
    result = _infer_log_result(entry)

    previous_value = entry.get('previous_value')
    if previous_value is None:
        if entry.get('previous_status') is not None:
            previous_value = entry.get('previous_status')
        elif entry.get('previous_stock') is not None:
            previous_value = entry.get('previous_stock')

    new_value = entry.get('new_value')
    if new_value is None:
        if entry.get('new_status') is not None:
            new_value = entry.get('new_status')
        elif entry.get('new_stock') is not None:
            new_value = entry.get('new_stock')
        elif entry.get('target_status') is not None:
            new_value = entry.get('target_status')
        elif entry.get('updated_fields'):
            new_value = ', '.join(str(f) for f in entry['updated_fields'])
        elif entry.get('changed_fields'):
            new_value = ', '.join(str(f) for f in entry['changed_fields'])

    ip_address = str(entry.get('ip_address') or entry.get('ip') or '').strip()

    formatted = {
        'timestamp': ts_iso,
        'timestamp_ist': ts_ist,
        'admin': entry.get('admin') or 'system',
        'admin_id': str(entry.get('admin_id') or ''),
        'action': action,
        'module': module,
        'record_id': record_id,
        'description': _build_log_description(entry, module, record_id),
        'previous_value': previous_value,
        'new_value': new_value,
        'ip_address': ip_address,
        'result': result,
    }
    # Preserve legacy keys for Dashboard.jsx compatibility
    for legacy_key in ('poster_id', 'poster_title', 'order_id', 'previous_status', 'new_status', 'changed_fields'):
        if legacy_key in entry:
            formatted[legacy_key] = entry[legacy_key]
    return formatted


def _query_filtered_logs(request, max_scan=1000):
    admin_filter = request.query_params.get('admin', '').strip().lower()
    module_filter = request.query_params.get('module', '').strip().lower()
    action_filter = request.query_params.get('action', '').strip().lower()
    record_id_filter = request.query_params.get('record_id', '').strip().lower()
    result_filter = request.query_params.get('result', '').strip().lower()
    search_filter = request.query_params.get('search', '').strip().lower()
    date_from = request.query_params.get('date_from', '').strip()
    date_to = request.query_params.get('date_to', '').strip()

    mongo_query = {}
    if date_from or date_to:
        ts_range = {}
        if date_from:
            dt_from = datetime.strptime(date_from, '%Y-%m-%d').replace(tzinfo=IST_TZ)
            ts_range['$gte'] = dt_from.astimezone(timezone.utc)
        if date_to:
            dt_to = datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59, second=59, tzinfo=IST_TZ)
            ts_range['$lte'] = dt_to.astimezone(timezone.utc)
        mongo_query['timestamp'] = ts_range

    cursor = (
        get_admin_logs_collection()
        .find(mongo_query, {'_id': 0})
        .sort('timestamp', -1)
        .limit(max_scan)
    )

    matched = []
    for raw in cursor:
        item = _format_audit_entry(raw)
        if admin_filter and admin_filter not in item['admin'].lower() and admin_filter not in item['admin_id'].lower():
            continue
        if module_filter and module_filter != 'all' and item['module'].lower() != module_filter:
            continue
        if action_filter and action_filter not in item['action'].lower():
            continue
        if record_id_filter and record_id_filter not in item['record_id'].lower():
            continue
        if result_filter and result_filter != 'all' and item['result'] != result_filter:
            continue
        if search_filter:
            haystack = ' '.join([
                item['admin'],
                item['admin_id'],
                item['action'],
                item['module'],
                item['record_id'],
                item['description'],
                str(item['previous_value'] or ''),
                str(item['new_value'] or ''),
                item['ip_address'],
            ]).lower()
            if search_filter not in haystack:
                continue
        matched.append(item)
    return matched


@method_decorator(never_cache, name='dispatch')
class AdminAuditLogsView(APIView):
    """
    Read-only endpoint for retrieving administrative activity logs from MongoDB.
    Supports both Dashboard ?limit=N and full-page ?page=&page_size=&filters.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        has_limit = 'limit' in request.query_params
        if has_limit:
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
        else:
            limit = None

        try:
            page = int(request.query_params.get('page', '1'))
            page_size = int(request.query_params.get('page_size', '25'))
        except (TypeError, ValueError):
            return Response(
                {'detail': 'page and page_size must be positive integers.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if page < 1 or not 1 <= page_size <= 100:
            return Response(
                {'detail': 'page must be >= 1 and page_size between 1 and 100.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            matched = _query_filtered_logs(request)
        except ValueError:
            return Response(
                {'detail': 'Invalid date_from or date_to format. Expected YYYY-MM-DD.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except PyMongoError as error:
            logger.error(
                'MongoDB administrator activity retrieval failed.',
                extra={'exception_type': type(error).__name__},
            )
            return Response(
                {
                    'available': False,
                    'logs': [],
                    'count': 0,
                    'detail': 'Recent administrator activity is temporarily unavailable.',
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if limit is not None:
            return Response(
                {'available': True, 'logs': matched[:limit], 'count': len(matched)},
                status=status.HTTP_200_OK,
            )

        total_count = len(matched)
        start = (page - 1) * page_size
        end = start + page_size
        page_items = matched[start:end]
        total_pages = max(1, (total_count + page_size - 1) // page_size)

        return Response(
            {
                'available': True,
                'logs': page_items,
                'count': total_count,
                'page': page,
                'page_size': page_size,
                'total_pages': total_pages,
            },
            status=status.HTTP_200_OK,
        )


class AdminAuditLogsExportCsvView(APIView):
    """
    GET /api/admin-portal/logs/export.csv
    Exports filtered audit logs as CSV (read-only).
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        try:
            matched = _query_filtered_logs(request, max_scan=2000)
        except ValueError:
            return Response({'detail': 'Invalid date format. Expected YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)
        except PyMongoError:
            return Response({'detail': 'Activity log service is temporarily unavailable.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        output = StringIO()
        writer = csv.writer(output)
        writer.writerow([
            'Timestamp (IST)',
            'Admin',
            'Admin ID',
            'Module',
            'Action Type',
            'Record ID',
            'Description',
            'Previous Value',
            'New Value',
            'IP Address',
            'Result',
        ])
        from utils.security_validation import sanitize_csv_cell
        for item in matched:
            writer.writerow([
                sanitize_csv_cell(item['timestamp_ist'] or item['timestamp']),
                sanitize_csv_cell(item['admin']),
                sanitize_csv_cell(item['admin_id']),
                sanitize_csv_cell(item['module']),
                sanitize_csv_cell(item['action']),
                sanitize_csv_cell(item['record_id']),
                sanitize_csv_cell(item['description']),
                sanitize_csv_cell('' if item['previous_value'] is None else str(item['previous_value'])),
                sanitize_csv_cell('' if item['new_value'] is None else str(item['new_value'])),
                sanitize_csv_cell(item['ip_address']),
                sanitize_csv_cell(item['result']),
            ])

        response = HttpResponse(output.getvalue(), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="activity_logs.csv"'
        return response