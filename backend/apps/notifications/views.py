"""
Notifications Management API Views
----------------------------------
Handles listing, filtering, unread counting, marking read/unread,
deleting notifications, and dispatching verified customer email notifications.
"""

from django.db.models import Q
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination

from .models import Notification, NotificationType
from .serializers import (
    NotificationSerializer,
    NotificationCreateSerializer,
    NotificationMarkReadSerializer,
)
from .services import (
    CustomerNotificationError,
    create_admin_notification,
    send_customer_email,
)
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated


class NotificationPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


@method_decorator(never_cache, name='dispatch')
class NotificationListView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/notifications/ - List notifications with filters & unread_count.
    POST /api/admin-portal/notifications/ - Create a notification (manual).
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    pagination_class = NotificationPagination

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return NotificationCreateSerializer
        return NotificationSerializer

    def get_queryset(self):
        queryset = Notification.objects.select_related(
            'related_order', 'related_product', 'related_customer'
        ).all()

        is_read = self.request.query_params.get('is_read')
        if is_read is not None and is_read != 'all':
            if is_read.lower() == 'true':
                queryset = queryset.filter(is_read=True)
            elif is_read.lower() == 'false':
                queryset = queryset.filter(is_read=False)

        type_filter = self.request.query_params.get('type', '').strip()
        if type_filter and type_filter.upper() != 'ALL':
            types = [t.strip() for t in type_filter.split(',') if t.strip()]
            queryset = queryset.filter(notification_type__in=types)

        search = self.request.query_params.get('search', '').strip()
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search)
                | Q(message__icontains=search)
                | Q(actor__icontains=search)
            )

        return queryset.order_by('-created_at')

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        try:
            unread_count = Notification.objects.filter(is_read=False).count()
        except Exception:
            unread_count = 0
        if isinstance(response.data, dict):
            response.data['unread_count'] = unread_count
        return response

    def perform_create(self, serializer):
        notification = serializer.save()
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'NOTIFICATION_CREATED',
                'notification_id': notification.id,
                'notification_type': notification.notification_type,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass


@method_decorator(never_cache, name='dispatch')
class NotificationDetailView(generics.RetrieveDestroyAPIView):
    """
    GET    /api/admin-portal/notifications/<pk>/ - Get notification.
    DELETE /api/admin-portal/notifications/<pk>/ - Delete notification.
    PATCH  /api/admin-portal/notifications/<pk>/ - Mark as read/unread.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get_queryset(self):
        return Notification.objects.all()

    def get_serializer_class(self):
        if self.request.method == 'PATCH':
            return NotificationMarkReadSerializer
        return NotificationSerializer

    def patch(self, request, *args, **kwargs):
        notification = self.get_object()
        serializer = self.get_serializer(data=request.data, partial=True)
        if serializer.is_valid():
            is_read = serializer.validated_data.get('is_read')
            if is_read is not None:
                notification.is_read = is_read
                notification.save(update_fields=['is_read'])
            try:
                from apps.admin_auth.mongo import get_admin_logs_collection
                get_admin_logs_collection().insert_one({
                    'admin': request.admin_user['username'],
                    'action': 'NOTIFICATION_UPDATED',
                    'notification_id': notification.id,
                    'is_read': notification.is_read,
                    'timestamp': timezone.now(),
                })
            except Exception:
                pass
            return Response(
                {'id': notification.id, 'is_read': notification.is_read},
                status=status.HTTP_200_OK,
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def destroy(self, request, *args, **kwargs):
        import uuid
        from apps.undo.models import UNDO_WINDOW_SECONDS, UndoAction

        instance = self.get_object()
        undo_action_id = str(uuid.uuid4())
        msg = 'Notification deleted successfully.'
        UndoAction.objects.create(
            action_id=undo_action_id,
            action_type='NOTIFICATION_DELETE',
            admin_username=request.admin_user['username'],
            admin_id=str(request.admin_user.get('_id', '')),
            affected_record_id=str(instance.id),
            affected_record_type='Notification',
            description=msg,
            previous_state={
                'notification_type': instance.notification_type,
                'title': instance.title,
                'message': instance.message,
                'is_read': instance.is_read,
                'actor': instance.actor,
                'related_order_id': instance.related_order_id,
                'related_product_id': instance.related_product_id,
                'related_customer_id': instance.related_customer_id,
                'metadata': instance.metadata or {},
                'created_at': instance.created_at.isoformat() if instance.created_at else None,
            },
            restoration_data={'deleted': True},
            expiry_at=timezone.now() + timezone.timedelta(seconds=UNDO_WINDOW_SECONDS),
        )
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'admin_id': str(request.admin_user.get('_id', '')),
                'action': 'NOTIFICATION_DELETED',
                'notification_id': instance.id,
                'record_type': 'Notification',
                'record_id': str(instance.id),
                'status': 'pending_undo',
                'timestamp': timezone.now(),
            })
        except Exception:
            pass
        instance.delete()
        return Response({
            'message': msg,
            'undo': {
                'action_id': undo_action_id,
                'expires_in_seconds': UNDO_WINDOW_SECONDS,
            },
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class NotificationReadAllView(APIView):
    """
    PATCH /api/admin-portal/notifications/read-all/ - Mark all notifications as read.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request):
        result = Notification.objects.filter(is_read=False).update(is_read=True)
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'action': 'NOTIFICATIONS_MARKED_READ',
                'count': result,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass
        return Response({'updated_count': result, 'unread_count': 0}, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class NotificationUnreadCountView(APIView):
    """
    GET /api/admin-portal/notifications/unread-count/ - Return unread notification count.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        count = Notification.objects.filter(is_read=False).count()
        return Response({'unread_count': count}, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class NotificationSendCustomerView(APIView):
    """
    POST /api/admin-portal/notifications/send-customer/
    Sends a verified customer notification via the configured email provider.
    Never pretends an email, SMS, or WhatsApp message was sent if unconfirmed.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        to_email = (request.data.get('email') or '').strip()
        subject = (request.data.get('subject') or '').strip()
        message = (request.data.get('message') or '').strip()
        channel = (request.data.get('channel') or 'email').strip().lower()
        order_id = request.data.get('order_id')

        if not subject or not message:
            return Response(
                {'error': 'Subject and message are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = send_customer_email(
                to_email=to_email,
                subject=subject,
                text_body=message,
                channel=channel,
            )
        except CustomerNotificationError as err:
            return Response(
                {'error': err.detail, 'code': err.code},
                status=err.status_code,
            )

        order_obj = None
        if order_id:
            try:
                from apps.orders.models import Order
                order_obj = Order.objects.filter(id=order_id).first()
            except Exception:
                order_obj = None

        create_admin_notification(
            NotificationType.USER_ACTION,
            f"Customer email sent to {to_email}",
            f"Subject: {subject}",
            actor=request.admin_user.get('username', 'admin'),
            related_order=order_obj,
            metadata={'recipient': to_email, 'channel': 'email', 'confirmed': True},
        )

        return Response(
            {
                'success': True,
                'message': f"Email notification confirmed delivered to {to_email}.",
                **result,
            },
            status=status.HTTP_200_OK,
        )
