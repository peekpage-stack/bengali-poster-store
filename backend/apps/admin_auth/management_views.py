from datetime import datetime, timezone

from django.utils import timezone as django_timezone
from django.utils.text import slugify
from pymongo.errors import DuplicateKeyError, PyMongoError
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .mongo import get_admin_collection, get_admin_logs_collection, get_roles_collection
from .permissions import IsMongoDBAdminAuthenticated
from .roles import ALL_PERMISSION_IDS, DEFAULT_ROLES, PERMISSIONS, get_admin_role_id, get_role


class AdminProfileSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False, allow_blank=True)
    full_name = serializers.CharField(max_length=255, required=False, allow_blank=True)


class AdminProfileView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        admin = request.admin_user
        return Response({
            'username': admin['username'],
            'email': admin.get('email', ''),
            'full_name': admin.get('full_name', ''),
            'admin_role': get_admin_role_id(admin),
            'role_name': request.admin_role['name'],
        })

    def patch(self, request):
        serializer = AdminProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not serializer.validated_data:
            return Response({'detail': 'Provide at least one profile field.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            get_admin_collection().update_one(
                {'_id': request.admin_user['_id']},
                {'$set': {
                    **serializer.validated_data,
                    'updated_at': django_timezone.now(),
                }},
            )
        except PyMongoError:
            return Response(
                {'detail': 'Administrator profile could not be updated.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({'message': 'Profile updated successfully.'})


class AdminProfilePasswordView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request):
        import bcrypt

        current_password = request.data.get('current_password')
        new_password = request.data.get('new_password')
        password_hash = request.admin_user.get('password')
        if not isinstance(current_password, str) or not isinstance(new_password, str):
            return Response({'detail': 'Current and new passwords are required.'}, status=status.HTTP_400_BAD_REQUEST)
        if len(new_password) < 8 or len(new_password.encode('utf-8')) > 72:
            return Response(
                {'detail': 'Password must be at least 8 characters and no more than 72 UTF-8 bytes.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            matches = isinstance(password_hash, str) and bcrypt.checkpw(
                current_password.encode('utf-8'),
                password_hash.encode('utf-8'),
            )
        except ValueError:
            matches = False
        if not matches:
            return Response({'detail': 'Current password is incorrect.'}, status=status.HTTP_400_BAD_REQUEST)

        new_hash = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt(rounds=12)).decode('utf-8')
        try:
            get_admin_collection().update_one(
                {'_id': request.admin_user['_id']},
                {
                    '$set': {'password': new_hash, 'updated_at': django_timezone.now()},
                    '$inc': {'token_version': 1},
                },
            )
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'action': 'ADMIN_PROFILE_PASSWORD_CHANGED',
                'timestamp': datetime.now(timezone.utc),
            })
        except PyMongoError:
            return Response(
                {'detail': 'Password could not be updated.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({'message': 'Password updated. Sign in again with your new password.'})


class AdminLoginHistoryView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        try:
            logs = list(
                get_admin_logs_collection()
                .find(
                    {'admin': request.admin_user['username'], 'action': 'LOGIN'},
                    {'_id': 0, 'action': 1, 'timestamp': 1},
                )
                .sort('timestamp', -1)
                .limit(50)
            )
        except PyMongoError:
            return Response(
                {'detail': 'Login history is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        for entry in logs:
            timestamp = entry.get('timestamp')
            if isinstance(timestamp, datetime):
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                entry['timestamp'] = timestamp.isoformat()
        return Response({'results': logs})


class AdminPermissionsView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        return Response({'results': list(PERMISSIONS)})


class AdminRoleListCreateView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        try:
            roles = {role['id']: role.copy() for role in DEFAULT_ROLES}
            for role in get_roles_collection().find({}, {'_id': 0}):
                roles[role['id']] = role
        except PyMongoError:
            return Response(
                {'detail': 'Roles are temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({'results': sorted(roles.values(), key=lambda role: role['name'])})

    def post(self, request):
        name = request.data.get('name')
        permissions = request.data.get('permissions', [])
        if not isinstance(name, str) or not name.strip():
            return Response({'detail': 'A role name is required.'}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(permissions, list) or not all(
            isinstance(permission, str) and permission in ALL_PERMISSION_IDS
            for permission in permissions
        ):
            return Response({'detail': 'Select valid permissions.'}, status=status.HTTP_400_BAD_REQUEST)
        role_id = slugify(name).replace('-', '_')[:80]
        if not role_id or role_id in {role['id'] for role in DEFAULT_ROLES}:
            return Response({'detail': 'Choose a unique role name.'}, status=status.HTTP_400_BAD_REQUEST)
        role = {
            'id': role_id,
            'name': name.strip(),
            'permissions': sorted(set(permissions)),
            'built_in': False,
            'created_at': django_timezone.now(),
        }
        try:
            roles_collection = get_roles_collection()
            roles_collection.create_index('id', unique=True, name='admin_role_id_unique')
            roles_collection.insert_one(role)
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'action': 'ADMIN_ROLE_CREATED',
                'target_role': role_id,
                'timestamp': django_timezone.now(),
            })
        except DuplicateKeyError:
            return Response({'detail': 'A role with that name already exists.'}, status=status.HTTP_409_CONFLICT)
        except PyMongoError:
            return Response({'detail': 'Role could not be created.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        role.pop('_id', None)
        return Response(role, status=status.HTTP_201_CREATED)


class AdminRoleDetailView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, role_id):
        try:
            role = get_role(role_id)
        except PyMongoError:
            return Response({'detail': 'Role could not be loaded.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        if not role:
            return Response({'detail': 'Role not found.'}, status=status.HTTP_404_NOT_FOUND)
        permissions = request.data.get('permissions', role.get('permissions', []))
        name = request.data.get('name', role['name'])
        if not isinstance(name, str) or not name.strip():
            return Response({'detail': 'A role name is required.'}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(permissions, list) or not all(
            isinstance(permission, str) and permission in ALL_PERMISSION_IDS
            for permission in permissions
        ):
            return Response({'detail': 'Select valid permissions.'}, status=status.HTTP_400_BAD_REQUEST)
        if role_id == 'super_admin':
            return Response(
                {'detail': 'Super Admin permissions cannot be changed.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        updated_role = {
            'id': role_id,
            'name': name.strip(),
            'permissions': sorted(set(permissions)),
            'built_in': role_id in {item['id'] for item in DEFAULT_ROLES},
        }
        try:
            get_roles_collection().update_one(
                {'id': role_id},
                {'$set': updated_role},
                upsert=True,
            )
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'action': 'ADMIN_ROLE_UPDATED',
                'target_role': role_id,
                'updated_fields': ['name', 'permissions'],
                'timestamp': django_timezone.now(),
            })
        except PyMongoError:
            return Response({'detail': 'Role could not be updated.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(updated_role)

    def delete(self, request, role_id):
        try:
            role = get_role(role_id)
        except PyMongoError:
            return Response({'detail': 'Role could not be loaded.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        if not role:
            return Response({'detail': 'Role not found.'}, status=status.HTTP_404_NOT_FOUND)
        if role.get('built_in'):
            return Response({'detail': 'Built-in roles cannot be deleted.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            if get_admin_collection().count_documents({'admin_role': role_id}):
                return Response(
                    {'detail': 'Reassign or deactivate administrators using this role first.'},
                    status=status.HTTP_409_CONFLICT,
                )
            import uuid
            from apps.undo.models import UNDO_WINDOW_SECONDS, UndoAction
            undo_action_id = str(uuid.uuid4())
            msg = f'Role "{role.get("name", role_id)}" deleted successfully.'
            UndoAction.objects.create(
                action_id=undo_action_id,
                action_type='ADMIN_ROLE_DELETE',
                admin_username=request.admin_user['username'],
                admin_id=str(request.admin_user.get('_id', '')),
                affected_record_id=role_id,
                affected_record_type='AdminRole',
                description=msg,
                previous_state={
                    'id': role.get('id', role_id),
                    'name': role.get('name', role_id),
                    'permissions': list(role.get('permissions', [])),
                },
                restoration_data={'deleted': True},
                expiry_at=django_timezone.now() + django_timezone.timedelta(seconds=UNDO_WINDOW_SECONDS),
            )
            get_roles_collection().delete_one({'id': role_id})
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'admin_id': str(request.admin_user.get('_id', '')),
                'action': 'ADMIN_ROLE_DELETED',
                'target_role': role_id,
                'record_type': 'AdminRole',
                'record_id': role_id,
                'status': 'pending_undo',
                'timestamp': django_timezone.now(),
            })
        except PyMongoError:
            return Response({'detail': 'Role could not be deleted.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({
            'message': msg,
            'undo': {
                'action_id': undo_action_id,
                'expires_in_seconds': UNDO_WINDOW_SECONDS,
            },
        }, status=status.HTTP_200_OK)
