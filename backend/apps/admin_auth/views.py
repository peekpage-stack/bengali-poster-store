"""
Admin Authentication & Audit Views
----------------------------------
Handles:
1. AdminLoginView: Validates passwords via bcrypt and returns a signed HS256 JWT.
2. AdminVerifyTokenView: Confirms active sessions when refreshing the React Admin Panel.
3. AdminAuditLogsView: Retrieves the latest administrative audit trail from MongoDB.
"""

from datetime import datetime, timezone, timedelta
import bcrypt
import jwt
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny

from .mongo import get_admin_collection, get_admin_logs_collection
from .permissions import IsMongoDBAdminAuthenticated

class AdminLoginView(APIView):
    """
    Authenticates an administrator against MongoDB Atlas.
    Method: POST
    Payload: { "username": "admin", "password": "your_password" }
    """
    permission_classes = [AllowAny]

    def post(self, request):
        username = request.data.get('username', '').strip()
        password = request.data.get('password', '').strip()

        if not username or not password:
            return Response(
                {'error': 'Username and password are required.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        admin_col = get_admin_collection()
        admin = admin_col.find_one({'username': username})

        # Bootstrap: If MongoDB has zero admins, create this first one automatically
        if not admin and admin_col.count_documents({}) == 0:
            hashed_pw = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
            admin_col.insert_one({
                'username': username,
                'password': hashed_pw,
                'role': 'admin',
                'created_at': datetime.now(timezone.utc)
            })
            admin = admin_col.find_one({'username': username})

        # Validate password hash with bcrypt
        if not admin or not bcrypt.checkpw(password.encode('utf-8'), admin['password'].encode('utf-8')):
            return Response(
                {'error': 'Invalid administrator username or password.'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        # Log this successful login into MongoDB audit logs
        logs_col = get_admin_logs_collection()
        client_ip = request.META.get('HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR'))
        logs_col.insert_one({
            'admin': username,
            'action': 'LOGIN',
            'ip': client_ip,
            'timestamp': datetime.now(timezone.utc)
        })

        # Generate a 7-day signed JWT
        payload = {
            'username': admin['username'],
            'role': admin.get('role', 'admin'),
            'exp': datetime.now(timezone.utc) + timedelta(days=7),
            'iat': datetime.now(timezone.utc)
        }
        token = jwt.encode(payload, settings.SECRET_KEY, algorithm='HS256')

        return Response({
            'message': 'Admin login successful',
            'token': token,
            'admin': {
                'username': admin['username'],
                'role': admin.get('role', 'admin')
            }
        }, status=status.HTTP_200_OK)


class AdminVerifyTokenView(APIView):
    """
    Validates token integrity during browser reloads on the Admin Panel.
    Method: GET
    Headers: Authorization: Bearer <token>
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        return Response({
            'valid': True,
            'username': request.admin_user.get('username'),
            'role': request.admin_user.get('role', 'admin')
        }, status=status.HTTP_200_OK)


class AdminAuditLogsView(APIView):
    """
    Fetches the 50 most recent administrative activity logs.
    Method: GET
    Headers: Authorization: Bearer <token>
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        logs_col = get_admin_logs_collection()
        # Query logs descending by timestamp, excluding the internal MongoDB _id
        logs = list(logs_col.find({}, {'_id': 0}).sort('timestamp', -1).limit(50))
        return Response({'logs': logs}, status=status.HTTP_200_OK)