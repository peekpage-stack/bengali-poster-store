from datetime import datetime

from django.apps import apps
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from pymongo.errors import PyMongoError
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_auth.mongo import (
    get_admin_collection,
    get_admin_logs_collection,
    get_roles_collection,
)
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from .models import UNDO_WINDOW_SECONDS, UndoAction

UNDO_PERMISSIONS = {
    'PRODUCT_DELETE': 'products',
    'PRODUCT_ARCHIVE': 'products',
    'BULK_PRODUCT_ARCHIVE': 'products',
    'CATEGORY_DELETE': 'products',
    'COLLECTION_DELETE': 'products',
    'COUPON_DELETE': 'promotions',
    'COUPON_TOGGLE': 'promotions',
    'CUSTOMER_BAN': 'customers',
    'CUSTOMER_DELETE': 'customers',
    'BULK_CUSTOMER_DELETE': 'customers',
    'ORDER_CANCEL': 'orders',
    'STOCK_ADJUSTMENT': 'inventory',
    'ADMIN_DELETE': 'admin_users',
    'ADMIN_ROLE_DELETE': 'roles',
    'BACKUP_DELETE': 'backups',
    'NOTIFICATION_DELETE': 'notifications',
    'SITE_CONTENT_DELETE': 'content',
    'SITE_SETTING_DELETE': 'content',
    'SOCIAL_LINK_DELETE': 'content',
}


class UndoConflict(Exception):
    pass


def serialize_pending_undo(action, now=None):
    now = now or timezone.now()
    remaining_seconds = max(0, int((action.expiry_at - now).total_seconds()))
    duration_seconds = max(
        1,
        int((action.expiry_at - action.created_at).total_seconds())
        if action.created_at
        else UNDO_WINDOW_SECONDS,
    )
    return {
        'action_id': action.action_id,
        'action_type': action.action_type,
        'record_id': action.affected_record_id,
        'record_type': action.affected_record_type,
        'message': action.description or f'{action.get_action_type_display()} completed.',
        'created_at': action.created_at.isoformat() if action.created_at else None,
        'expiry_at': action.expiry_at.isoformat(),
        'expires_in_seconds': remaining_seconds,
        'duration_seconds': duration_seconds,
        'server_now': now.isoformat(),
    }


@method_decorator(never_cache, name='dispatch')
class PendingUndoActionsView(APIView):
    """
    GET /api/admin-portal/undo/pending/
    Returns all currently pending, non-expired undo actions owned by the
    authenticated administrator so the 30-second countdown survives page reloads,
    navigation, and logout/re-login without resetting the server deadline.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        now = timezone.now()
        admin_id = str(request.admin_user.get('_id', ''))
        username = request.admin_user.get('username', '')

        # Finalize any overdue pending actions so they cannot be undone later
        UndoAction.objects.filter(
            status='pending',
            executed=False,
            expiry_at__lte=now,
        ).update(status='expired')

        owner_q = Q(admin_id=admin_id) if admin_id else Q(admin_username=username)
        actions = (
            UndoAction.objects.filter(
                owner_q,
                status='pending',
                executed=False,
                expiry_at__gt=now,
            )
            .order_by('-created_at')[:20]
        )

        role_id = request.admin_role.get('id', '') if getattr(request, 'admin_role', None) else ''
        perms = set(request.admin_role.get('permissions', [])) if getattr(request, 'admin_role', None) else set()
        results = []
        for action in actions:
            req_perm = UNDO_PERMISSIONS.get(action.action_type)
            if role_id != 'super_admin' and (not req_perm or req_perm not in perms):
                continue
            results.append(serialize_pending_undo(action, now=now))

        return Response({
            'server_now': now.isoformat(),
            'results': results,
        }, status=status.HTTP_200_OK)


class UndoActionView(generics.GenericAPIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, action_id):
        try:
            with transaction.atomic():
                action = UndoAction.objects.select_for_update().get(action_id=action_id)
                admin_id = str(request.admin_user.get('_id', ''))
                if action.admin_id and action.admin_id != admin_id:
                    return Response(
                        {'error': 'You do not have permission to undo this action.', 'code': 'undo_forbidden'},
                        status=status.HTTP_403_FORBIDDEN,
                    )
                if not action.admin_id and action.admin_username != request.admin_user.get('username'):
                    return Response(
                        {'error': 'You do not have permission to undo this action.', 'code': 'undo_forbidden'},
                        status=status.HTTP_403_FORBIDDEN,
                    )
                required_permission = UNDO_PERMISSIONS.get(action.action_type)
                if (
                    request.admin_role.get('id') != 'super_admin'
                    and (
                        not required_permission
                        or required_permission not in request.admin_role.get('permissions', [])
                    )
                ):
                    return Response(
                        {'error': 'You do not have permission to undo this action.', 'code': 'undo_forbidden'},
                        status=status.HTTP_403_FORBIDDEN,
                    )
                if action.status != 'pending' or action.executed:
                    return Response(
                        {'error': 'This action has already been processed.', 'code': 'undo_already_processed'},
                        status=status.HTTP_409_CONFLICT,
                    )
                now = timezone.now()
                if now >= action.expiry_at:
                    action.status = 'expired'
                    action.save(update_fields=['status'])
                    return Response(
                        {'error': 'The undo window has expired.', 'code': 'undo_expired'},
                        status=status.HTTP_410_GONE,
                    )

                self._restore(action)
                get_admin_logs_collection().insert_one({
                    'admin': request.admin_user['username'],
                    'admin_id': admin_id,
                    'action': f'UNDO_{action.action_type}',
                    'action_id': action.action_id,
                    'record_id': action.affected_record_id,
                    'record_type': action.affected_record_type,
                    'status': 'undone',
                    'undo_timestamp': now,
                    'timestamp': now,
                })
                action.status = 'undone'
                action.executed = True
                action.restored_at = now
                action.save(update_fields=['status', 'executed', 'restored_at'])
        except UndoAction.DoesNotExist:
            return Response(
                {'error': 'Undo action was not found.', 'code': 'undo_not_found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except UndoConflict as error:
            UndoAction.objects.filter(action_id=action_id, status='pending').update(status='conflicted')
            return Response(
                {'error': str(error), 'code': 'undo_conflict'},
                status=status.HTTP_409_CONFLICT,
            )
        except IntegrityError:
            UndoAction.objects.filter(action_id=action_id, status='pending').update(status='conflicted')
            return Response(
                {'error': 'The original data conflicts with a record that now exists.', 'code': 'undo_conflict'},
                status=status.HTTP_409_CONFLICT,
            )
        except PyMongoError:
            return Response(
                {'error': 'Undo was not completed because the activity log is unavailable.', 'code': 'undo_audit_unavailable'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response({'success': True, 'message': self._success_message(action.action_type)})

    def _restore(self, action):
        restore = {
            'PRODUCT_DELETE': self._restore_product,
            'PRODUCT_ARCHIVE': self._restore_product,
            'BULK_PRODUCT_ARCHIVE': self._restore_bulk_products,
            'CATEGORY_DELETE': self._restore_category,
            'COLLECTION_DELETE': self._restore_collection,
            'COUPON_DELETE': self._restore_coupon,
            'COUPON_TOGGLE': self._restore_coupon_toggle,
            'CUSTOMER_BAN': self._restore_customer_ban,
            'CUSTOMER_DELETE': self._restore_customer,
            'BULK_CUSTOMER_DELETE': self._restore_bulk_customers,
            'ORDER_CANCEL': self._restore_order,
            'STOCK_ADJUSTMENT': self._restore_stock,
            'ADMIN_DELETE': self._restore_admin_user,
            'ADMIN_ROLE_DELETE': self._restore_admin_role,
            'BACKUP_DELETE': self._restore_backup_record,
            'NOTIFICATION_DELETE': self._restore_notification,
            'SITE_CONTENT_DELETE': self._restore_site_content,
            'SITE_SETTING_DELETE': self._restore_site_setting,
            'SOCIAL_LINK_DELETE': self._restore_social_link,
        }.get(action.action_type)
        if not restore:
            raise UndoConflict('This action type cannot be undone.')
        restore(action)

    @staticmethod
    def _record(model_label, record_id):
        model = apps.get_model(model_label)
        try:
            return model.objects.select_for_update().get(pk=record_id)
        except (model.DoesNotExist, ValueError, TypeError):
            raise UndoConflict('The affected record no longer exists.')

    @classmethod
    def _restore_product(cls, action):
        poster = cls._record('products.Poster', action.affected_record_id)
        expected = action.restoration_data
        if (
            'expected_is_active' in expected
            and poster.is_active != expected['expected_is_active']
        ) or (
            'expected_is_archived' in expected
            and poster.is_archived != expected['expected_is_archived']
        ) or (
            action.action_type == 'PRODUCT_DELETE'
            and 'expected_is_archived' not in expected
            and not poster.is_archived
        ):
            raise UndoConflict('The product has changed since this action and cannot be restored safely.')
        poster.is_active = action.previous_state.get('is_active', True)
        poster.is_archived = action.previous_state.get('is_archived', False)
        poster.save(update_fields=['is_active', 'is_archived', 'updated_at'])

    @classmethod
    def _restore_bulk_products(cls, action):
        Poster = apps.get_model('products.Poster')
        items = action.previous_state.get('items', [])
        if not items:
            raise UndoConflict('No product snapshot data is available to restore.')
        for entry in items:
            poster = Poster.objects.select_for_update().filter(pk=entry['id']).first()
            if poster:
                poster.is_active = entry.get('is_active', True)
                poster.is_archived = entry.get('is_archived', False)
                poster.save(update_fields=['is_active', 'is_archived', 'updated_at'])

    @classmethod
    def _restore_category(cls, action):
        Category = apps.get_model('products.Category')
        previous = action.previous_state
        if Category.objects.filter(pk=action.affected_record_id).exists():
            raise UndoConflict('A category with this record ID already exists.')
        if Category.objects.filter(slug=previous['slug']).exists():
            raise UndoConflict('Another category is now using this slug.')
        category = Category.objects.create(
            id=action.affected_record_id,
            name_en=previous['name_en'],
            name_bn=previous.get('name_bn', ''),
            slug=previous['slug'],
            description=previous.get('description', ''),
            display_order=previous.get('display_order', 0),
            is_active=previous.get('is_active', True),
            thumbnail=previous.get('thumbnail') or None,
        )
        poster_ids = previous.get('poster_ids', [])
        m2m_poster_ids = previous.get('m2m_poster_ids', [])
        Poster = apps.get_model('products.Poster')
        posters = list(Poster.objects.select_for_update().filter(pk__in=poster_ids))
        if len(posters) != len(set(poster_ids)):
            raise UndoConflict('One or more products linked to this category no longer exist.')
        if any(poster.category_fk_id is not None for poster in posters):
            raise UndoConflict('One or more linked products have since been assigned to another category.')
        Poster.objects.filter(pk__in=poster_ids).update(category_fk=category)
        if m2m_poster_ids:
            category.posters.add(*Poster.objects.filter(pk__in=m2m_poster_ids))

    @classmethod
    def _restore_collection(cls, action):
        Collection = apps.get_model('products.Collection')
        previous = action.previous_state
        if Collection.objects.filter(pk=action.affected_record_id).exists():
            raise UndoConflict('A collection with this record ID already exists.')
        if Collection.objects.filter(slug=previous['slug']).exists():
            raise UndoConflict('Another collection is now using this slug.')
        collection = Collection.objects.create(
            id=action.affected_record_id,
            name_en=previous['name_en'],
            name_bn=previous.get('name_bn', ''),
            slug=previous['slug'],
            rule_type=previous.get('rule_type', 'MANUAL'),
            rule_value=previous.get('rule_value', ''),
            display_order=previous.get('display_order', 0),
            is_active=previous.get('is_active', True),
            description=previous.get('description', ''),
        )
        items = previous.get('items')
        product_ids = previous.get('product_ids', [])
        Poster = apps.get_model('products.Poster')
        posters = list(Poster.objects.select_for_update().filter(pk__in=product_ids))
        if len(posters) != len(set(product_ids)):
            raise UndoConflict('One or more products linked to this collection no longer exist.')
        CollectionItem = apps.get_model('products.CollectionItem')
        CollectionItem.objects.bulk_create([
            CollectionItem(
                collection=collection,
                poster_id=item['poster_id'] if isinstance(item, dict) else item,
                display_order=item.get('display_order', index) if isinstance(item, dict) else index,
            )
            for index, item in enumerate(items or product_ids)
        ])

    @classmethod
    def _restore_coupon(cls, action):
        Coupon = apps.get_model('promotions.Coupon')
        previous = action.previous_state
        if Coupon.objects.filter(pk=action.affected_record_id).exists():
            raise UndoConflict('A coupon with this record ID already exists.')
        if Coupon.objects.filter(code__iexact=previous['code']).exists():
            raise UndoConflict('Another coupon is now using this code.')
        coupon = Coupon.objects.create(
            id=action.affected_record_id,
            code=previous['code'],
            discount_type=previous['discount_type'],
            discount_value=previous['discount_value'],
            min_order_amount=previous.get('min_order_amount', 0),
            max_discount_amount=previous.get('max_discount_amount'),
            start_date=datetime.fromisoformat(previous['start_date']),
            expiry_date=datetime.fromisoformat(previous['expiry_date']),
            usage_limit=previous.get('usage_limit'),
            per_customer_limit=previous.get('per_customer_limit', 1),
            usage_count=previous.get('usage_count', 0),
            is_active=previous.get('is_active', True),
        )
        coupon.applicable_products.set(previous.get('product_ids', []))
        coupon.applicable_categories.set(previous.get('category_ids', []))
        usage_rows = previous.get('usages', [])
        if usage_rows:
            CouponUsage = apps.get_model('promotions.CouponUsage')
            restored_usages = [
                CouponUsage(
                    coupon=coupon,
                    order_id=usage['order_id'],
                    used_at=datetime.fromisoformat(usage['used_at']),
                )
                for usage in usage_rows
            ]
            CouponUsage.objects.bulk_create(restored_usages)
            for usage, restored_usage in zip(usage_rows, restored_usages):
                restored_usage.used_at = datetime.fromisoformat(usage['used_at'])
            CouponUsage.objects.bulk_update(restored_usages, ['used_at'])

    @classmethod
    def _restore_coupon_toggle(cls, action):
        coupon = cls._record('promotions.Coupon', action.affected_record_id)
        expected = action.restoration_data.get('expected_is_active')
        if expected is None or coupon.is_active != expected:
            raise UndoConflict('The coupon status changed after this action.')
        coupon.is_active = action.previous_state['is_active']
        coupon.save(update_fields=['is_active', 'updated_at'])

    @classmethod
    def _restore_customer_ban(cls, action):
        ban = cls._record('accounts.CustomerBanHistory', action.affected_record_id)
        if ban.unbanned_at is not None:
            raise UndoConflict('This customer ban has already been lifted.')
        ban.unbanned_at = timezone.now()
        ban.unbanned_by = action.admin_username
        ban.save(update_fields=['unbanned_at', 'unbanned_by'])
        superseded_ids = action.previous_state.get('superseded_bans', [])
        if superseded_ids:
            CustomerBanHistory = apps.get_model('accounts.CustomerBanHistory')
            now = timezone.now()
            active_previous_bans = CustomerBanHistory.objects.select_for_update().filter(
                pk__in=superseded_ids,
                user_id=ban.user_id,
                unbanned_by=f'superseded by {action.admin_username}',
            ).filter(
                Q(expires_at__isnull=True) | Q(expires_at__gt=now)
            )
            active_previous_bans.update(unbanned_at=None, unbanned_by='')

    @classmethod
    def _restore_customer(cls, action):
        User = apps.get_model('accounts.User')
        user = User.objects.select_for_update().filter(pk=action.affected_record_id).first()
        if user:
            user.is_deleted = False
            user.deleted_at = None
            user.is_active = action.previous_state.get('is_active', True)
            user.save(update_fields=['is_deleted', 'deleted_at', 'is_active', 'updated_at'])
        else:
            data = action.restoration_data or {}
            User.objects.create(
                id=int(action.affected_record_id),
                email=data.get('email'),
                phone=data.get('phone'),
                full_name=data.get('full_name', ''),
                is_active=data.get('is_active', True),
                date_of_birth=data.get('date_of_birth'),
                gender=data.get('gender', ''),
                whatsapp_number=data.get('whatsapp_number', ''),
                admin_notes=data.get('admin_notes', ''),
                password=data.get('password', ''),
            )

    @classmethod
    def _restore_bulk_customers(cls, action):
        User = apps.get_model('accounts.User')
        items = action.previous_state.get('items', [])
        if not items:
            raise UndoConflict('No customer snapshot data is available to restore.')
        for entry in items:
            user = User.objects.select_for_update().filter(pk=entry['id']).first()
            if user:
                user.is_deleted = False
                user.deleted_at = None
                user.is_active = entry.get('is_active', True)
                user.save(update_fields=['is_deleted', 'deleted_at', 'is_active', 'updated_at'])

    @classmethod
    def _restore_order(cls, action):
        order = cls._record('orders.Order', action.affected_record_id)
        if order.status != 'CANCELLED' or order.inventory_restored is not True:
            raise UndoConflict('The order has changed since cancellation and cannot be restored safely.')
        expected = action.restoration_data
        if (
            order.cancellation_reason != expected.get('cancellation_reason')
            or (order.cancelled_at.isoformat() if order.cancelled_at else None) != expected.get('cancelled_at')
        ):
            raise UndoConflict('The order was changed after cancellation.')
        previous = action.previous_state
        item_rows = previous.get('inventory')
        if not isinstance(item_rows, list) or not item_rows:
            raise UndoConflict('The original inventory snapshot is unavailable.')
        Poster = apps.get_model('products.Poster')
        for item in item_rows:
            poster = cls._record('products.Poster', item['poster_id'])
            if poster.stock != item['after_cancel']:
                raise UndoConflict('Product inventory changed after cancellation.')
        for item in item_rows:
            poster = Poster.objects.select_for_update().get(pk=item['poster_id'])
            poster.stock = item['before_cancel']
            poster.save(update_fields=['stock', 'updated_at'])
            StockMovement = apps.get_model('inventory.StockMovement')
            StockMovement.objects.create(
                poster=poster,
                movement_type='CORRECTION',
                quantity_change=item['before_cancel'] - item['after_cancel'],
                running_balance=poster.stock,
                reason=f'Undo of cancellation for order #{order.pk}',
                admin=action.admin_username,
                order=order,
                note='Order cancellation reversed within the undo window',
            )
        order.status = previous['status']
        order.cancellation_reason = previous.get('cancellation_reason', '')
        order.cancelled_at = None
        order.inventory_restored = False
        order.save(update_fields=[
            'status', 'cancellation_reason', 'cancelled_at', 'inventory_restored', 'updated_at',
        ])
        OrderStatusHistory = apps.get_model('orders.OrderStatusHistory')
        OrderStatusHistory.objects.create(
            order=order,
            previous_status='CANCELLED',
            new_status=order.status,
            actor_type='ADMIN',
            changed_by=action.admin_username,
            customer_visible_note='Order cancellation reversed within the undo window',
        )

    @classmethod
    def _restore_stock(cls, action):
        movement = cls._record('inventory.StockMovement', action.affected_record_id)
        poster = cls._record('products.Poster', movement.poster_id)
        expected_stock = action.restoration_data.get('current_stock')
        if expected_stock is None or poster.stock != expected_stock:
            raise UndoConflict('Product inventory changed after this adjustment.')
        target_stock = action.previous_state['stock']
        difference = target_stock - poster.stock
        poster.stock = target_stock
        poster.save(update_fields=['stock', 'updated_at'])
        if difference:
            StockMovement = apps.get_model('inventory.StockMovement')
            StockMovement.objects.create(
                poster=poster,
                movement_type='CORRECTION',
                quantity_change=difference,
                running_balance=target_stock,
                reason=f'Undo of movement #{movement.pk}',
                admin=action.admin_username,
                note='Reversed within the undo window',
            )

    @classmethod
    def _restore_admin_user(cls, action):
        username = action.affected_record_id
        previous = action.previous_state or {}
        admin_col = get_admin_collection()
        target = admin_col.find_one({'username': username})
        if not target:
            raise UndoConflict('The administrator account no longer exists.')
        admin_col.update_one(
            {'username': username},
            {'$set': {
                'is_active': previous.get('is_active', True),
                'active': previous.get('active', True),
                'updated_at': timezone.now(),
            }},
        )

    @classmethod
    def _restore_admin_role(cls, action):
        previous = action.previous_state or {}
        role_id = previous.get('id') or action.affected_record_id
        roles_col = get_roles_collection()
        if roles_col.find_one({'id': role_id}):
            raise UndoConflict('A role with this ID already exists.')
        roles_col.insert_one({
            'id': role_id,
            'name': previous.get('name', role_id),
            'permissions': list(previous.get('permissions', [])),
            'built_in': False,
            'updated_at': timezone.now(),
        })

    @classmethod
    def _restore_backup_record(cls, action):
        BackupRecord = apps.get_model('backups.BackupRecord')
        record = BackupRecord.objects.select_for_update().filter(
            backup_id=action.affected_record_id
        ).first()
        if not record:
            raise UndoConflict('Backup record no longer exists.')
        if not record.is_deleted:
            raise UndoConflict('Backup record is already active.')
        previous = action.previous_state or {}
        record.is_deleted = False
        record.status = previous.get('status', 'completed')
        record.deleted_at = None
        record.deleted_by = ''
        record.save(update_fields=['is_deleted', 'status', 'deleted_at', 'deleted_by', 'updated_at'])

    @classmethod
    def _restore_notification(cls, action):
        Notification = apps.get_model('notifications.Notification')
        previous = action.previous_state or {}
        if Notification.objects.filter(pk=action.affected_record_id).exists():
            raise UndoConflict('Notification already exists.')
        notif = Notification.objects.create(
            id=int(action.affected_record_id),
            notification_type=previous['notification_type'],
            title=previous['title'],
            message=previous['message'],
            is_read=previous.get('is_read', False),
            actor=previous.get('actor', ''),
            related_order_id=previous.get('related_order_id'),
            related_product_id=previous.get('related_product_id'),
            related_customer_id=previous.get('related_customer_id'),
            metadata=previous.get('metadata') or {},
        )
        if previous.get('created_at'):
            Notification.objects.filter(pk=notif.pk).update(
                created_at=datetime.fromisoformat(previous['created_at'])
            )

    @classmethod
    def _restore_site_content(cls, action):
        SiteContent = apps.get_model('site_content.SiteContent')
        previous = action.previous_state or {}
        if SiteContent.objects.filter(pk=action.affected_record_id).exists():
            raise UndoConflict('A content block with this ID already exists.')
        if SiteContent.objects.filter(key=previous['key']).exists():
            raise UndoConflict('Another content block is now using this key.')
        SiteContent.objects.create(
            id=int(action.affected_record_id),
            key=previous['key'],
            title=previous.get('title', ''),
            body=previous.get('body', ''),
            effective_date=previous.get('effective_date'),
            is_published=previous.get('is_published', True),
        )

    @classmethod
    def _restore_site_setting(cls, action):
        SiteSetting = apps.get_model('site_content.SiteSetting')
        previous = action.previous_state or {}
        if SiteSetting.objects.filter(pk=action.affected_record_id).exists():
            raise UndoConflict('A setting with this ID already exists.')
        if SiteSetting.objects.filter(name=previous['name']).exists():
            raise UndoConflict('Another setting is now using this name.')
        SiteSetting.objects.create(
            id=int(action.affected_record_id),
            name=previous['name'],
            value=previous.get('value', ''),
            description=previous.get('description', ''),
        )

    @classmethod
    def _restore_social_link(cls, action):
        SocialMediaLink = apps.get_model('site_content.SocialMediaLink')
        previous = action.previous_state or {}
        if SocialMediaLink.objects.filter(pk=action.affected_record_id).exists():
            raise UndoConflict('A social link with this ID already exists.')
        SocialMediaLink.objects.create(
            id=int(action.affected_record_id),
            platform=previous['platform'],
            url=previous['url'],
            display_order=previous.get('display_order', 0),
            is_active=previous.get('is_active', True),
        )

    @staticmethod
    def _success_message(action_type):
        messages = {
            'PRODUCT_DELETE': 'Deletion undone successfully. Product restored.',
            'PRODUCT_ARCHIVE': 'Product restored successfully.',
            'BULK_PRODUCT_ARCHIVE': 'Bulk product deletion undone successfully.',
            'CATEGORY_DELETE': 'Deletion undone successfully. Category restored.',
            'COLLECTION_DELETE': 'Deletion undone successfully. Collection restored.',
            'COUPON_DELETE': 'Deletion undone successfully. Coupon restored.',
            'COUPON_TOGGLE': 'Coupon status restored.',
            'CUSTOMER_BAN': 'Customer ban reversed.',
            'CUSTOMER_DELETE': 'Deletion undone successfully. Customer account restored.',
            'BULK_CUSTOMER_DELETE': 'Bulk customer deletion undone successfully.',
            'ORDER_CANCEL': 'Order cancellation reversed.',
            'STOCK_ADJUSTMENT': 'Stock adjustment reversed.',
            'ADMIN_DELETE': 'Deletion undone successfully. Admin account reactivated.',
            'ADMIN_ROLE_DELETE': 'Deletion undone successfully. Role restored.',
            'BACKUP_DELETE': 'Deletion undone successfully. Backup log restored.',
            'NOTIFICATION_DELETE': 'Deletion undone successfully. Notification restored.',
            'SITE_CONTENT_DELETE': 'Deletion undone successfully. Content block restored.',
            'SITE_SETTING_DELETE': 'Deletion undone successfully. Setting restored.',
            'SOCIAL_LINK_DELETE': 'Deletion undone successfully. Social link restored.',
        }
        return messages.get(action_type, 'Deletion undone successfully.')
