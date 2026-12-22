"""
Admin User Management API Views
-----------------------------
Handles CRUD operations for MongoDB-stored admin users.
Separate from authentication views - this is for managing the admin_users collection.
"""

from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.utils import timezone
from django.conf import settings
import bcrypt
import jwt
import re
import secrets
from rest_framework import generics, status, serializers
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from pymongo.errors import PyMongoError, DuplicateKeyError

from .permissions import IsMongoDBAdminAuthenticated
from .mongo import get_admin_collection, get_admin_logs_collection
from .roles import get_admin_role_id, get_role


# ============================================================================
# Serializers
# ============================================================================

class AdminUserSerializer(serializers.Serializer):
    """
    Serializer for admin user data from MongoDB.
    Note: Some fields are read-only as they are managed by MongoDB.
    """
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    full_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    admin_role = serializers.CharField(max_length=80, required=False, default='product_manager')
    is_active = serializers.BooleanField(default=True)
    token_version = serializers.IntegerField(required=False, default=0)

    def validate_username(self, value):
        if len(value) < 3:
            raise serializers.ValidationError("Username must be at least 3 characters.")
        return value.lower()


class AdminUserCreateSerializer(serializers.Serializer):
    """
    Serializer for creating new admin users.
    """
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    full_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    admin_role = serializers.CharField(max_length=80, default='product_manager')

    def validate_username(self, value):
        if len(value) < 3:
            raise serializers.ValidationError("Username must be at least 3 characters.")
        return value.lower()

    def validate_password(self, value):
        if len(value.encode('utf-8')) > 72:
            raise serializers.ValidationError("Password must be no more than 72 UTF-8 bytes.")
        return value


class AdminUserUpdateSerializer(serializers.Serializer):
    """
    Serializer for updating admin user.
    """
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    full_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    admin_role = serializers.CharField(max_length=80, required=False)
    is_active = serializers.BooleanField(required=False)


# ============================================================================
# Pagination
# ============================================================================

class AdminUserPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


# ============================================================================
# Views
# ============================================================================

class AdminUserListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/admin-users/ - List admin users
    POST /api/admin-portal/admin-users/ - Create new admin user
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    pagination_class = AdminUserPagination

    def get(self, request, *args, **kwargs):
        try:
            admin_col = get_admin_collection()

            # Build query filter
            query = {}
            username_filter = request.query_params.get('username', '').strip()
            role_filter = request.query_params.get('role')
            is_active_filter = request.query_params.get('is_active')

            if username_filter:
                query['username'] = {'$regex': re.escape(username_filter), '$options': 'i'}
            if role_filter:
                query['admin_role'] = role_filter
            if is_active_filter is not None:
                if is_active_filter.lower() not in ('true', 'false'):
                    return Response(
                        {'error': 'is_active must be either true or false.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                if is_active_filter.lower() == 'true':
                    query['$and'] = [
                        {'is_active': {'$ne': False}},
                        {'active': {'$ne': False}},
                    ]
                else:
                    query['$or'] = [{'is_active': False}, {'active': False}]

            # Pagination metadata
            total = admin_col.count_documents(query)
            page = max(1, int(request.query_params.get('page', 1)))
            default_page_size = AdminUserPagination.page_size
            page_size = min(100, max(1, int(request.query_params.get('page_size', default_page_size))))
            admin_users = list(
                admin_col.find(query)
                .sort('created_at', -1)
                .skip((page - 1) * page_size)
                .limit(page_size)
            )
            formatted_users = [self.serialize_admin_user(user) for user in admin_users]

            return Response({
                'results': formatted_users,
                'count': total,
                'next': None if page * page_size >= total else f"?page={page + 1}",
                'previous': None if page <= 1 else f"?page={page - 1}",
            }, status=status.HTTP_200_OK)

        except PyMongoError as e:
            return Response(
                {'error': 'Administrator database is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        except ValueError:
            return Response(
                {'error': 'page and page_size must be valid integers.'},
                status=status.HTTP_400_BAD_REQUEST
            )

    @staticmethod
    def serialize_admin_user(user):
        return {
            'username': user.get('username', ''),
            'email': user.get('email'),
            'full_name': user.get('full_name', ''),
            'admin_role': get_admin_role_id(user),
            'is_active': user.get('is_active', user.get('active', True)) is not False
                and user.get('active', True) is not False,
            'created_at': user.get('created_at'),
            'updated_at': user.get('updated_at'),
        }

    def post(self, request, *args, **kwargs):
        """Create a new admin user."""
        serializer = AdminUserCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        username = serializer.validated_data['username'].lower()
        password = serializer.validated_data['password']
        admin_role_id = serializer.validated_data['admin_role']
        if admin_role_id == 'super_admin':
            return Response(
                {'error': 'Choose an existing non-Super Admin role.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            role = get_role(admin_role_id)
            admin_col = get_admin_collection()
            username_exists = admin_col.find_one({'username': username})
        except PyMongoError as e:
            return Response(
                {'error': 'Administrator database is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        if not role:
            return Response(
                {'error': 'Choose an existing non-Super Admin role.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if username_exists:
            return Response({'error': 'Username already exists.'}, status=status.HTTP_409_CONFLICT)

        # Hash password with bcrypt
        password_hash = bcrypt.hashpw(
            password.encode('utf-8'),
            bcrypt.gensalt(rounds=12)
        ).decode('utf-8')

        # Create admin user document
        admin_user = {
            'username': username,
            'password': password_hash,
            'role': 'admin',
            'admin_role': admin_role_id,
            'is_active': True,
            'active': True,
            'email': serializer.validated_data.get('email'),
            'full_name': serializer.validated_data.get('full_name', ''),
            'token_version': 0,
            'created_at': timezone.now(),
            'updated_at': timezone.now(),
        }

        try:
            admin_col.insert_one(admin_user)

            # Log the creation
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'action': 'ADMIN_USER_CREATED',
                'target_username': username,
                'timestamp': timezone.now(),
            })

            # Return sanitized admin user without _id or password
            return Response({
                'message': 'Admin user created successfully.',
                'admin_user': self.serialize_admin_user(admin_user),
            }, status=status.HTTP_201_CREATED)

        except DuplicateKeyError:
            return Response(
                {'error': 'Username already exists.'},
                status=status.HTTP_409_CONFLICT
            )
        except PyMongoError as e:
            return Response(
                {'error': 'Administrator database is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )


class AdminUserDetailView(generics.GenericAPIView):
    """
    GET    /api/admin-portal/admin-users/<pk>/ - Get admin user details
    PATCH  /api/admin-portal/admin-users/<pk>/ - Update admin user
    DELETE /api/admin-portal/admin-users/<pk>/ - Deactivate admin user
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = AdminUserSerializer

    def get(self, request, pk):
        try:
            admin_col = get_admin_collection()
            user = admin_col.find_one({'username': pk})

            if not user:
                return Response(
                    {'error': 'Admin user not found.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            user.pop('_id', None)
            return Response({
                'admin_user': AdminUserListCreateView.serialize_admin_user(user),
            }, status=status.HTTP_200_OK)

        except PyMongoError as e:
            return Response(
                {'error': 'Administrator database is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )

    def patch(self, request, pk):
        """Update admin user."""
        if pk == request.admin_user['username']:
            return Response(
                {'error': 'Cannot modify your own admin account through this endpoint.'},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = AdminUserUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        admin_col = get_admin_collection()
        try:
            existing = admin_col.find_one({'username': pk})
        except PyMongoError as e:
            return Response(
                {'error': 'Administrator database is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        if not existing:
            return Response({'error': 'Admin user not found.'}, status=status.HTTP_404_NOT_FOUND)
        if get_admin_role_id(existing) == 'super_admin':
            return Response(
                {'error': 'Super Admin accounts cannot be changed here.'},
                status=status.HTTP_403_FORBIDDEN
            )
        update_fields = {'$set': {'updated_at': timezone.now()}}

        if 'email' in serializer.validated_data:
            update_fields['$set']['email'] = serializer.validated_data['email']
        if 'full_name' in serializer.validated_data:
            update_fields['$set']['full_name'] = serializer.validated_data['full_name']
        if 'admin_role' in serializer.validated_data:
            admin_role_id = serializer.validated_data['admin_role']
            try:
                target_role = get_role(admin_role_id)
            except PyMongoError as e:
                return Response(
                    {'error': 'Administrator database is temporarily unavailable.'},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE
                )
            if admin_role_id == 'super_admin' or not target_role:
                return Response(
                    {'error': 'Choose an existing non-Super Admin role.'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            update_fields['$set']['admin_role'] = admin_role_id
        if 'is_active' in serializer.validated_data:
            update_fields['$set']['is_active'] = serializer.validated_data['is_active']
            update_fields['$set']['active'] = serializer.validated_data['is_active']
            if not serializer.validated_data['is_active']:
                update_fields['$inc'] = {'token_version': 1}

        try:
            result = admin_col.update_one(
                {'username': pk},
                update_fields
            )

            if result.matched_count == 0:
                return Response(
                    {'error': 'Admin user not found.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Log the update
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'action': 'ADMIN_USER_UPDATED',
                'target_username': pk,
                'updated_fields': list(serializer.validated_data.keys()),
                'timestamp': timezone.now(),
            })

            return Response({'message': 'Admin user updated successfully.'}, status=status.HTTP_200_OK)

        except PyMongoError as e:
            return Response(
                {'error': 'Administrator database is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )

    def delete(self, request, pk):
        """Deactivate admin user (hard delete from DB for simplicity)."""
        if pk == request.admin_user['username']:
            return Response(
                {'error': 'Cannot delete your own admin account through this endpoint.'},
                status=status.HTTP_403_FORBIDDEN
            )

        admin_col = get_admin_collection()

        try:
            target = admin_col.find_one({'username': pk})
            if not target:
                return Response(
                    {'error': 'Admin user not found.'},
                    status=status.HTTP_404_NOT_FOUND
                )
            if get_admin_role_id(target) == 'super_admin':
                return Response(
                    {'error': 'Super Admin accounts cannot be deactivated.'},
                    status=status.HTTP_403_FORBIDDEN
                )

            previous_active = target.get('is_active', True)
            previous_active_alias = target.get('active', True)
            result = admin_col.update_one(
                {'username': pk},
                {'$set': {
                    'is_active': False,
                    'active': False,
                    'updated_at': timezone.now(),
                }, '$inc': {'token_version': 1}},
            )
            if result.matched_count == 0:
                return Response(
                    {'error': 'Admin user not found.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            import uuid
            from apps.undo.models import UNDO_WINDOW_SECONDS, UndoAction
            undo_action_id = str(uuid.uuid4())
            msg = f'Admin user "{pk}" deactivated successfully.'
            UndoAction.objects.create(
                action_id=undo_action_id,
                action_type='ADMIN_DELETE',
                admin_username=request.admin_user['username'],
                admin_id=str(request.admin_user.get('_id', '')),
                affected_record_id=pk,
                affected_record_type='AdminUser',
                description=msg,
                previous_state={
                    'is_active': previous_active,
                    'active': previous_active_alias,
                },
                restoration_data={'is_active': False},
                expiry_at=timezone.now() + timezone.timedelta(seconds=UNDO_WINDOW_SECONDS),
            )

            # Log the deletion
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'admin_id': str(request.admin_user.get('_id', '')),
                'action': 'ADMIN_USER_DEACTIVATED',
                'target_username': pk,
                'record_type': 'AdminUser',
                'record_id': pk,
                'status': 'pending_undo',
                'timestamp': timezone.now(),
            })

            return Response(
                {
                    'message': msg,
                    'undo': {
                        'action_id': undo_action_id,
                        'expires_in_seconds': UNDO_WINDOW_SECONDS,
                    },
                },
                status=status.HTTP_200_OK
            )

        except PyMongoError as e:
            return Response(
                {'error': 'Administrator database is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )


class AdminUserPasswordUpdateView(generics.GenericAPIView):
    """
    PATCH /api/admin-portal/admin-users/<pk>/password/ - Update admin password
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk):
        if pk == request.admin_user['username']:
            return Response(
                {'error': 'Cannot change your own password through this endpoint.'},
                status=status.HTTP_403_FORBIDDEN
            )

        new_password = request.data.get('new_password')
        if (
            not isinstance(new_password, str)
            or len(new_password) < 8
            or len(new_password.encode('utf-8')) > 72
        ):
            return Response(
                {'error': 'Password must be at least 8 characters and no more than 72 UTF-8 bytes.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        admin_col = get_admin_collection()
        try:
            target = admin_col.find_one({'username': pk})
        except PyMongoError as e:
            return Response(
                {'error': 'Administrator database is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        if not target:
            return Response({'error': 'Admin user not found.'}, status=status.HTTP_404_NOT_FOUND)
        if get_admin_role_id(target) == 'super_admin':
            return Response(
                {'error': 'Super Admin passwords must be changed from that account’s profile.'},
                status=status.HTTP_403_FORBIDDEN
            )
        password_hash = bcrypt.hashpw(
            new_password.encode('utf-8'),
            bcrypt.gensalt(rounds=12)
        ).decode('utf-8')

        try:
            result = admin_col.update_one(
                {'username': pk},
                {
                    '$set': {'password': password_hash, 'updated_at': timezone.now()},
                    '$inc': {'token_version': 1},
                }
            )

            if result.matched_count == 0:
                return Response(
                    {'error': 'Admin user not found.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Log the password change
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'action': 'ADMIN_USER_PASSWORD_CHANGED',
                'target_username': pk,
                'timestamp': timezone.now(),
            })

            return Response({'message': 'Password updated successfully.'}, status=status.HTTP_200_OK)

        except PyMongoError as e:
            return Response(
                {'error': 'Administrator database is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )