"""
Admin Custom Permission Class
-----------------------------
Validates bearer tokens sent from the local React Admin Panel.
Bypasses the default Django ORM auth table and confirms validity against MongoDB.
"""

import jwt
from django.conf import settings
from rest_framework.permissions import BasePermission
from rest_framework.exceptions import AuthenticationFailed
from .mongo import get_admin_collection

class IsMongoDBAdminAuthenticated(BasePermission):
    """
    Custom permission for admin-only endpoints (/api/products/manage/, /api/orders/admin/, etc.).
    Steps:
    1. Extracts 'Authorization: Bearer <token>' header.
    2. Decodes token with HS256 signature and Django SECRET_KEY.
    3. Confirms role == 'admin' in token payload.
    4. Validates that the username still exists inside MongoDB Atlas.
    5. Injects request.admin_user into the request lifecycle.
    """

    def has_permission(self, request, view):
        auth_header = request.headers.get('Authorization')

        # Check for Authorization header with Bearer schema
        if not auth_header or not auth_header.startswith('Bearer '):
            raise AuthenticationFailed('Admin authorization token is missing or malformed.')

        token = auth_header.split(' ')[1].strip()

        try:
            # Decode and verify token signature and expiry
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=['HS256'])

            # Verify that the role claims admin privileges
            if payload.get('role') != 'admin':
                raise AuthenticationFailed('Access forbidden: Insufficient admin permissions.')

            username = payload.get('username')
            if not username:
                raise AuthenticationFailed('Invalid token payload: missing username.')

            # Check if this admin exists in MongoDB
            admin_col = get_admin_collection()
            admin_user = admin_col.find_one({'username': username})

            if not admin_user:
                raise AuthenticationFailed('Admin account does not exist in the database.')

            # Attach admin document to request for downstream views/audit logging
            request.admin_user = admin_user
            return True

        except jwt.ExpiredSignatureError:
            raise AuthenticationFailed('Admin session expired. Please log in again.')
        except jwt.PyJWTError:
            raise AuthenticationFailed('Invalid admin token signature.')